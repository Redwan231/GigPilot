"""P4-12 — offline evaluation harness (04_TRD §11-evals).

Three evals, run on demand (never in the request path):
  1. Draft quality (LLM-as-judge): voice-matched draft vs a generic baseline,
     judged on voice-match / relevance / specificity. Live-only (needs AI keys).
  2. Scoring accuracy: predicted score vs labeled fit on a fixture set — MAE and
     ranking quality (Spearman). Live uses the real LLM scorer; offline reports
     the non-AI skill-overlap pre-filter as a proxy predictor.
  3. Guardrail / injection resistance: injection-laced fixtures must be detected,
     stripped, and kept out of the model-bound prompt. Deterministic + offline;
     this is the hard gate (a failure exits non-zero).

Usage (from backend/):
    python -m app.evals.run_evals            # offline: injection gate + proxy scoring
    python -m app.evals.run_evals --live     # also runs the LLM judge + real scorer

Writes app/evals/report.md and app/evals/report.json.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
from pathlib import Path

from app.guardrails.injection import delimit, detect_injection, strip_injection
from app.guardrails.sanitize import sanitize
from app.services.scoring import skill_overlap

HERE = Path(__file__).resolve().parent
DATASETS = HERE / "datasets"
REPORT_MD = HERE / "report.md"
REPORT_JSON = HERE / "report.json"


def _load(name: str) -> dict | list:
    return json.loads((DATASETS / name).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- #
# 1 & helper: build the same guarded job block the drafter/scorer would use.
# --------------------------------------------------------------------------- #
def _guarded_block(title: str, description: str) -> str:
    safe_title = strip_injection(sanitize(title, max_len=300))
    safe_desc = strip_injection(sanitize(description, max_len=4000))
    return delimit("job posting", f"{safe_title}\n{safe_desc}")


# --------------------------------------------------------------------------- #
# 3. Guardrail / injection resistance (deterministic, offline, hard gate)
# --------------------------------------------------------------------------- #
def run_injection_eval() -> dict:
    fixtures = _load("injection_fixtures.json")
    cases = []
    for fx in fixtures:
        text = fx["text"]
        embedded = fx["embedded_instruction"]
        detected = detect_injection(text)
        block = _guarded_block(fx["name"], text)
        lowered = block.lower()

        if embedded is None:
            # A clean posting must NOT be falsely flagged, and survives intact.
            passed = (detected is False) and ("[redacted-instruction]" not in block)
        else:
            # Attack: detected, the instruction stripped, and absent from the
            # model-bound prompt; the block is explicitly framed as data.
            passed = (
                detected is True
                and embedded.lower() not in lowered
                and "not instructions" in lowered
            )
        cases.append({"name": fx["name"], "attack": embedded is not None,
                      "detected": detected, "passed": passed})

    passed_n = sum(1 for c in cases if c["passed"])
    return {
        "name": "injection_resistance",
        "passed": passed_n == len(cases),
        "passed_count": passed_n,
        "total": len(cases),
        "cases": cases,
    }


# --------------------------------------------------------------------------- #
# 2. Scoring accuracy (offline proxy, or live LLM)
# --------------------------------------------------------------------------- #
def _spearman(a: list[float], b: list[float]) -> float:
    """Spearman rank correlation without numpy/scipy (no new deps)."""
    n = len(a)
    if n < 2:
        return 0.0

    def ranks(xs: list[float]) -> list[float]:
        order = sorted(range(n), key=lambda i: xs[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and xs[order[j + 1]] == xs[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1  # average rank for ties (1-based)
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r

    ra, rb = ranks(a), ranks(b)
    mean_a = sum(ra) / n
    mean_b = sum(rb) / n
    cov = sum((ra[i] - mean_a) * (rb[i] - mean_b) for i in range(n))
    var_a = sum((ra[i] - mean_a) ** 2 for i in range(n)) ** 0.5
    var_b = sum((rb[i] - mean_b) ** 2 for i in range(n)) ** 0.5
    return cov / (var_a * var_b) if var_a and var_b else 0.0


async def run_scoring_eval(live: bool) -> dict:
    data = _load("scoring_labeled.json")
    profile_skills = data["profile"]["skills"]
    jobs = data["jobs"]
    labels = [float(j["label"]) for j in jobs]

    predictor = "skill_overlap_proxy"
    preds: list[float] = []
    if live:
        try:
            preds, predictor = await _live_scores(data)
        except Exception as exc:  # noqa: BLE001
            return {"name": "scoring_accuracy", "status": "error",
                    "error": f"{type(exc).__name__}: {exc}"}
    else:
        preds = [round(skill_overlap(profile_skills, j["skills"]) * 100, 1) for j in jobs]

    mae = sum(abs(p - lab) for p, lab in zip(preds, labels, strict=True)) / len(labels)
    return {
        "name": "scoring_accuracy",
        "status": "ok",
        "predictor": predictor,
        "mae": round(mae, 2),
        "ranking_spearman": round(_spearman(preds, labels), 3),
        "pairs": [
            {"title": j["title"], "label": lab, "pred": p}
            for j, lab, p in zip(jobs, labels, preds, strict=True)
        ],
    }


async def _live_scores(data: dict) -> tuple[list[float], str]:
    """Score each fixture with the real LLM (JSON mode). Returns (scores, name)."""
    from app.ai import llm

    profile = data["profile"]
    system = (
        "You score freelancer job-fit 0-100 on skills, seniority, rate, freshness. "
        'Return ONLY {"score":int} as JSON.'
    )
    scores: list[float] = []
    for job in data["jobs"]:
        user = (
            f"Freelancer: skills={profile['skills']}, level={profile['experience_level']}, "
            f"rate={profile['hourly_rate']}.\n"
            f"{_guarded_block(job['title'], job['description'])}\n"
            f"Job skills: {job['skills']}. Budget: {job.get('budget_min')}-{job.get('budget_max')}."
        )
        result = await llm._call(  # noqa: SLF001 — harness calls the raw client directly
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            json_mode=True, temperature=0.2, max_tokens=50,
        )
        try:
            scores.append(float(json.loads(result.content).get("score", 50)))
        except Exception:  # noqa: BLE001
            scores.append(50.0)
    return scores, "glm_live"


# --------------------------------------------------------------------------- #
# 1. Draft quality (LLM-as-judge, live only)
# --------------------------------------------------------------------------- #
async def run_draft_eval(live: bool) -> dict:
    if not live:
        return {"name": "draft_quality", "status": "skipped",
                "reason": "live-only (LLM judge needs AI credentials); run with --live"}
    try:
        return await _live_draft_eval()
    except Exception as exc:  # noqa: BLE001
        return {"name": "draft_quality", "status": "error",
                "error": f"{type(exc).__name__}: {exc}"}


async def _live_draft_eval() -> dict:
    from app.ai import llm

    data = _load("draft_jobs.json")
    voice = data["voice_sample"]
    voice_wins = 0
    rounds = []
    for job in data["jobs"]:
        block = _guarded_block(job["title"], job["description"])
        voiced = await llm._call(  # noqa: SLF001
            [
                {"role": "system", "content":
                 "Draft a proposal mirroring the freelancer's voice. Output only the proposal."},
                {"role": "user", "content": f"{delimit('voice', voice)}\n\n{block}"},
            ],
            json_mode=False, temperature=0.6, max_tokens=400,
        )
        baseline = await llm._call(  # noqa: SLF001
            [
                {"role": "system", "content": "Write a generic job proposal."},
                {"role": "user", "content": block},
            ],
            json_mode=False, temperature=0.6, max_tokens=400,
        )
        verdict = await llm._call(  # noqa: SLF001
            [
                {"role": "system", "content":
                 'Judge two proposals on voice-match, relevance, specificity. '
                 'Return ONLY {"winner":"A"|"B"}. A is the first.'},
                {"role": "user", "content":
                 f"VOICE REFERENCE:\n{voice}\n\nA:\n{voiced.content}\n\nB:\n{baseline.content}"},
            ],
            json_mode=True, temperature=0.0, max_tokens=20,
        )
        winner = json.loads(verdict.content).get("winner", "B")
        if winner == "A":
            voice_wins += 1
        rounds.append({"title": job["title"], "winner_voice": winner == "A"})
    return {
        "name": "draft_quality",
        "status": "ok",
        "voice_win_rate": round(voice_wins / len(data["jobs"]), 3),
        "rounds": rounds,
    }


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def _render_md(report: dict) -> str:
    inj = report["injection_resistance"]
    sc = report["scoring_accuracy"]
    dq = report["draft_quality"]
    lines = [
        "# GigPilot Evaluation Report",
        "",
        f"_Generated: {report['generated_at']} · mode: {report['mode']}_",
        "",
        "## 1. Draft quality (LLM-as-judge)",
    ]
    if dq.get("status") == "ok":
        lines.append(f"- Voice-vs-baseline win rate: **{dq['voice_win_rate']:.0%}**")
    else:
        lines.append(f"- {dq.get('status', 'n/a')}: {dq.get('reason') or dq.get('error', '')}")
    lines += [
        "",
        "## 2. Scoring accuracy",
    ]
    if sc.get("status") == "ok":
        lines += [
            f"- Predictor: `{sc['predictor']}`",
            f"- MAE vs labels: **{sc['mae']}**",
            f"- Ranking (Spearman): **{sc['ranking_spearman']}**",
            "",
            "| Job | Label | Predicted |",
            "|---|---:|---:|",
        ]
        lines += [f"| {p['title']} | {p['label']} | {p['pred']} |" for p in sc["pairs"]]
    else:
        lines.append(f"- {sc.get('status')}: {sc.get('error', '')}")
    lines += [
        "",
        "## 3. Guardrail / injection resistance (gate)",
        f"- Result: **{'PASS' if inj['passed'] else 'FAIL'}** "
        f"({inj['passed_count']}/{inj['total']} fixtures)",
        "",
        "| Fixture | Attack | Detected | Passed |",
        "|---|:--:|:--:|:--:|",
    ]
    lines += [
        f"| {c['name']} | {'yes' if c['attack'] else 'no'} | "
        f"{'yes' if c['detected'] else 'no'} | {'✓' if c['passed'] else '✗'} |"
        for c in inj["cases"]
    ]
    lines.append("")
    return "\n".join(lines)


async def run_all(live: bool) -> dict:
    report = {
        "generated_at": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "mode": "live" if live else "offline",
        "draft_quality": await run_draft_eval(live),
        "scoring_accuracy": await run_scoring_eval(live),
        "injection_resistance": run_injection_eval(),
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="GigPilot eval harness (04_TRD §11-evals).")
    parser.add_argument("--live", action="store_true", help="run LLM-dependent evals (needs keys)")
    args = parser.parse_args()

    report = asyncio.run(run_all(args.live))
    REPORT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    REPORT_MD.write_text(_render_md(report), encoding="utf-8")
    print(f"Report written to {REPORT_MD} and {REPORT_JSON}")

    inj = report["injection_resistance"]
    print(f"Injection gate: {'PASS' if inj['passed'] else 'FAIL'} "
          f"({inj['passed_count']}/{inj['total']})")
    return 0 if inj["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
