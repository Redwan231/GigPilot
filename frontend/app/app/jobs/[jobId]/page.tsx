"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ExternalLink,
  Copy,
  Download,
  RefreshCw,
  CheckCircle2,
  Sparkles,
  ChevronDown,
} from "lucide-react";
import {
  Button,
  Card,
  Textarea,
  Skeleton,
  ScoreChip,
  PlatformBadge,
  ErrorState,
  Modal,
  useToast,
} from "@/components/ui";
import {
  useJob,
  useScoreJob,
  useScoreWhy,
  useDraft,
  useCreateProposal,
  useCredits,
} from "@/lib/api/hooks";
import { ApiError } from "@/lib/api/client";
import { formatBudget, timeAgo } from "@/lib/utils";
import type { ScoreDetail } from "@/lib/api/types";

const DIM_LABELS: Record<string, string> = {
  skills: "Skills",
  seniority: "Seniority",
  rate: "Rate fit",
  freshness: "Freshness",
};
const DIM_ORDER = ["skills", "seniority", "rate", "freshness"];

function DimensionBars({ dimensions }: { dimensions: Record<string, number> }) {
  return (
    <div className="flex flex-col gap-2">
      {DIM_ORDER.filter((k) => k in dimensions).map((k) => {
        const v = Math.max(0, Math.min(100, Number(dimensions[k])));
        return (
          <div key={k} className="flex items-center gap-3">
            <span className="w-20 text-small text-text-muted">
              {DIM_LABELS[k] ?? k}
            </span>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-2">
              <div
                className="h-full rounded-full bg-accent"
                style={{ width: `${v}%` }}
              />
            </div>
            <span className="w-8 text-right text-small tabular-nums text-text">
              {v}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export default function JobDetailPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const router = useRouter();
  const { toast } = useToast();

  const { data: job, isLoading, isError, refetch } = useJob(jobId);
  const { data: credits } = useCredits();
  const scoreJob = useScoreJob();
  const scoreWhy = useScoreWhy();
  const draftMut = useDraft();
  const createProposal = useCreateProposal();

  const [score, setScore] = useState<ScoreDetail | null>(null);
  const [whyOpen, setWhyOpen] = useState(false);
  const [reasoning, setReasoning] = useState<string | null>(null);

  const [draft, setDraft] = useState<string | null>(null);
  const [voiceMatched, setVoiceMatched] = useState<boolean | null>(null);
  const [confirmRegen, setConfirmRegen] = useState(false);
  const [used, setUsed] = useState(false);
  const draftRef = useRef<HTMLTextAreaElement>(null);

  // Sync local score/reasoning from the fetched job.
  useEffect(() => {
    if (job?.score) {
      setScore(job.score);
      setReasoning(job.score.reasoning ?? null);
    }
  }, [job]);

  const noCredits = credits?.drafts_remaining === 0;

  const runScore = () => {
    scoreJob.mutate(jobId, {
      onSuccess: (res) =>
        setScore({
          score: res.score,
          confidence: res.confidence,
          dimensions: res.dimensions,
          reasoning: res.reasoning,
        }),
      onError: (e) => {
        if (e instanceof ApiError && e.status === 429) toast(e.message, "error");
        else if (e instanceof ApiError && e.status === 400)
          toast("Complete your profile before scoring jobs.", "error");
        else toast("Scoring failed — please retry.", "error");
      },
    });
  };

  const toggleWhy = () => {
    const opening = !whyOpen;
    setWhyOpen(opening);
    if (opening && !reasoning) {
      scoreWhy.mutate(jobId, {
        onSuccess: (r) => setReasoning(r.reasoning),
        onError: () => toast("Couldn't load reasoning.", "error"),
      });
    }
  };

  const runDraft = () => {
    draftMut.mutate(jobId, {
      onSuccess: (res) => {
        setDraft(res.draft);
        setVoiceMatched(res.voice_matched);
        setUsed(false);
      },
      onError: (e) => {
        if (e instanceof ApiError && e.status === 402)
          toast(e.message, "error");
        else
          toast("Draft failed — your credit was not charged. Retry.", "error");
      },
    });
  };

  const copyDraft = async () => {
    if (!draft) return;
    try {
      await navigator.clipboard.writeText(draft);
      toast("Copied to clipboard", "success");
    } catch {
      toast("Couldn't copy.", "error");
    }
  };

  const exportDraft = (ext: "txt" | "md") => {
    if (!draft) return;
    const blob = new Blob([draft], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `proposal-${jobId.slice(0, 8)}.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const markUsed = () => {
    if (!draft) return;
    createProposal.mutate(
      { job_id: jobId, content: draft, voice_matched: voiceMatched ?? false },
      {
        onSuccess: () => {
          setUsed(true);
          toast("Saved to your proposals", "success");
        },
        onError: () => toast("Couldn't save proposal.", "error"),
      },
    );
  };

  if (isLoading) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  if (isError || !job) {
    return <ErrorState message="We couldn't load this job." onRetry={() => refetch()} />;
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div>
        <Button variant="ghost" size="sm" onClick={() => router.back()}>
          ← Back to feed
        </Button>
      </div>

      {/* Header */}
      <div className="flex flex-col gap-2">
        <h1 className="text-h1 text-text">{job.title}</h1>
        <div className="flex flex-wrap items-center gap-2 text-small text-text-muted">
          <PlatformBadge platform={job.platform} />
          {job.company && <span>{job.company}</span>}
          <span>· {formatBudget(job.budget_min, job.budget_max, job.currency)}</span>
          {job.posted_at && <span>· {timeAgo(job.posted_at)}</span>}
        </div>
        <a
          href={job.url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex w-fit items-center gap-1 text-small text-accent hover:underline"
        >
          View original <ExternalLink className="h-3.5 w-3.5" aria-hidden />
        </a>
      </div>

      {/* Score panel */}
      <Card className="flex flex-col gap-4">
        <h2 className="text-h3 text-text">Match score</h2>
        {score ? (
          <>
            <div className="flex items-center gap-4">
              <ScoreChip score={score.score} size="lg" />
              <div className="text-small text-text-muted">
                Confidence {Math.round(Number(score.confidence) * 100)}%
              </div>
            </div>
            <DimensionBars dimensions={score.dimensions} />
            <div>
              <button
                onClick={toggleWhy}
                aria-expanded={whyOpen}
                className="inline-flex items-center gap-1 text-small text-accent hover:underline"
              >
                Why this score?
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform ${whyOpen ? "rotate-180" : ""}`}
                  aria-hidden
                />
              </button>
              {whyOpen && (
                <div className="mt-2 rounded-sm bg-surface-2 p-3 text-small text-text">
                  {scoreWhy.isPending && !reasoning ? (
                    <Skeleton className="h-16 w-full" />
                  ) : (
                    <p className="whitespace-pre-wrap">{reasoning}</p>
                  )}
                </div>
              )}
            </div>
          </>
        ) : (
          <div>
            <p className="mb-3 text-small text-text-muted">
              See how well this job fits your profile across skills, seniority,
              rate and freshness.
            </p>
            <Button loading={scoreJob.isPending} onClick={runScore}>
              Score this job
            </Button>
          </div>
        )}
      </Card>

      {/* Draft panel */}
      <Card className="flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <h2 className="text-h3 text-text">Proposal draft</h2>
          {voiceMatched === false && (
            <span className="rounded-full bg-warn-tint px-2 py-0.5 text-caption text-warn">
              Cold-start · not voice-matched
            </span>
          )}
          {voiceMatched === true && (
            <span className="inline-flex items-center gap-1 rounded-full bg-success-tint px-2 py-0.5 text-caption text-success">
              <Sparkles className="h-3 w-3" aria-hidden /> In your voice
            </span>
          )}
        </div>

        {draftMut.isPending ? (
          <div className="flex flex-col gap-2">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-32 w-full" />
            <p className="text-small text-text-muted">Drafting in your voice…</p>
          </div>
        ) : draft === null ? (
          <div className="flex flex-col gap-3">
            {noCredits ? (
              <p className="rounded-sm bg-warn-tint px-3 py-2 text-small text-warn">
                You&apos;ve used all your drafts this month.{" "}
                <a href="/app/settings" className="font-medium underline">
                  Upgrade to Pro
                </a>{" "}
                for more.
              </p>
            ) : (
              <p className="text-small text-text-muted">
                Generate a proposal tailored to this job. Uses 1 draft credit
                {credits ? ` (${credits.drafts_remaining} left)` : ""}.
              </p>
            )}
            <Button
              onClick={runDraft}
              disabled={noCredits}
              loading={draftMut.isPending}
              className="self-start"
            >
              Generate proposal
            </Button>
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            <Textarea
              ref={draftRef}
              label="Draft"
              hideLabel
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={12}
              className="font-mono text-small"
            />
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" onClick={copyDraft}>
                <Copy className="h-3.5 w-3.5" aria-hidden /> Copy
              </Button>
              <Button variant="secondary" size="sm" onClick={() => exportDraft("txt")}>
                <Download className="h-3.5 w-3.5" aria-hidden /> .txt
              </Button>
              <Button variant="secondary" size="sm" onClick={() => exportDraft("md")}>
                <Download className="h-3.5 w-3.5" aria-hidden /> .md
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setConfirmRegen(true)}
                disabled={noCredits}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Regenerate
              </Button>
              <Button
                size="sm"
                onClick={markUsed}
                loading={createProposal.isPending}
                disabled={used}
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />
                {used ? "Marked as used" : "Mark as used"}
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Description */}
      <Card>
        <h2 className="mb-2 text-h3 text-text">Job description</h2>
        <p className="whitespace-pre-line leading-relaxed text-small text-text-muted">
          {job.description}
        </p>
      </Card>

      <Modal
        open={confirmRegen}
        onClose={() => setConfirmRegen(false)}
        title="Regenerate proposal?"
        description="This uses another draft credit and replaces the current draft."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmRegen(false)}>
              Cancel
            </Button>
            <Button
              onClick={() => {
                setConfirmRegen(false);
                runDraft();
              }}
            >
              Regenerate
            </Button>
          </>
        }
      />
    </div>
  );
}
