import { cn } from "@/lib/utils";
import { scoreBand } from "@/lib/utils";

const badgeBase =
  "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-caption uppercase";

/** Neutral platform badge (§5.3). */
export function PlatformBadge({ platform }: { platform: string }) {
  return (
    <span className={cn(badgeBase, "bg-surface-2 text-text-muted")}>
      {platform}
    </span>
  );
}

type Outcome = "draft" | "used" | "won" | "lost" | "no_response" | "pending";

const statusStyles: Record<string, string> = {
  draft: "bg-surface-2 text-text-muted",
  used: "bg-info-tint text-info",
  won: "bg-success-tint text-success",
  lost: "bg-danger-tint text-danger",
  no_response: "bg-warn-tint text-warn",
  pending: "bg-surface-2 text-text-muted",
};

const statusLabels: Record<string, string> = {
  draft: "Draft",
  used: "Used",
  won: "Won",
  lost: "Lost",
  no_response: "No response",
  pending: "Pending",
};

/** Proposal status/outcome badge (§5.3). Never color-only — text always shown. */
export function StatusBadge({ status }: { status: Outcome | string }) {
  const key = status.replace("-", "_");
  return (
    <span className={cn(badgeBase, statusStyles[key] ?? statusStyles.draft)}>
      {statusLabels[key] ?? key}
    </span>
  );
}

/**
 * Score chip colored by band, but the number is always shown — never color
 * alone (§5.3, §7). Size `lg` for the detail panel's big number.
 */
export function ScoreChip({
  score,
  size = "md",
}: {
  score: number;
  size?: "md" | "lg";
}) {
  const band = scoreBand(score);
  const bandStyle: Record<string, string> = {
    low: "bg-danger-tint text-danger",
    mid: "bg-warn-tint text-warn",
    high: "bg-success-tint text-success",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center justify-center rounded-sm font-semibold tabular-nums",
        bandStyle[band],
        size === "lg" ? "min-w-[64px] px-3 py-1.5 text-h3" : "min-w-[44px] px-2 py-0.5 text-small",
      )}
      aria-label={`Match score ${score} out of 100`}
    >
      {score}
    </span>
  );
}
