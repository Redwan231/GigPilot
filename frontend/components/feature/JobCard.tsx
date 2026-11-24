"use client";

import Link from "next/link";
import { Button, Card, PlatformBadge, ScoreChip } from "@/components/ui";
import { formatBudget, timeAgo } from "@/lib/utils";
import type { JobListItem } from "@/lib/api/types";

/**
 * Job card (02_AppFlow §4.5): title, platform badge, snippet, budget, posted
 * time, skill tags, and a score chip if scored — else an inline "Score" button
 * that scores the job in place.
 */
export function JobCard({
  job,
  onScore,
  scoring,
}: {
  job: JobListItem;
  onScore: (id: string) => void;
  scoring: boolean;
}) {
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Link
            href={`/app/jobs/${job.id}`}
            className="line-clamp-2 text-h3 text-text hover:text-accent"
          >
            {job.title}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-small text-text-muted">
            <PlatformBadge platform={job.platform} />
            {job.company && <span className="truncate">{job.company}</span>}
            {job.posted_at && <span>· {timeAgo(job.posted_at)}</span>}
          </div>
        </div>
        <div className="shrink-0">
          {job.score ? (
            <ScoreChip score={job.score.score} />
          ) : (
            <Button
              size="sm"
              variant="secondary"
              loading={scoring}
              onClick={() => onScore(job.id)}
            >
              Score
            </Button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <span className="text-small font-medium text-text">
          {formatBudget(job.budget_min, job.budget_max, job.currency)}
        </span>
        {job.skills.slice(0, 5).map((s) => (
          <span
            key={s}
            className="rounded-full bg-surface-2 px-2 py-0.5 text-caption text-text-muted"
          >
            {s}
          </span>
        ))}
      </div>
    </Card>
  );
}
