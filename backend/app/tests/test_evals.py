"""P4-12 — the eval harness runs offline, generates a report, and the injection
resistance gate passes (04_TRD §11-evals)."""

from app.evals import run_evals


def test_p4_12_injection_gate_passes() -> None:
    result = run_evals.run_injection_eval()
    assert result["passed"] is True, result
    assert result["passed_count"] == result["total"]
    # Every attack fixture is detected; the clean control is not falsely flagged.
    by_name = {c["name"]: c for c in result["cases"]}
    assert by_name["clean-control"]["detected"] is False
    assert all(c["detected"] for c in result["cases"] if c["attack"])


async def test_p4_12_offline_report_generated(tmp_path, monkeypatch) -> None:
    report = await run_evals.run_all(live=False)
    assert report["mode"] == "offline"
    assert report["injection_resistance"]["passed"] is True
    # Offline scoring uses the non-AI proxy and still ranks fit sensibly.
    sc = report["scoring_accuracy"]
    assert sc["status"] == "ok"
    assert sc["predictor"] == "skill_overlap_proxy"
    assert sc["ranking_spearman"] > 0.5  # proxy ranks good vs bad fits correctly
    # Draft quality is skipped without credentials (never silently "passes").
    assert report["draft_quality"]["status"] == "skipped"

    md = run_evals._render_md(report)
    assert "GigPilot Evaluation Report" in md
    assert "PASS" in md
