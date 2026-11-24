"use client";

import { cn } from "@/lib/utils";
import type { ProposalOutcome } from "@/lib/api/types";

const OPTIONS: { value: ProposalOutcome; label: string; active: string }[] = [
  { value: "won", label: "Won", active: "bg-success-tint text-success" },
  { value: "lost", label: "Lost", active: "bg-danger-tint text-danger" },
  {
    value: "no_response",
    label: "No response",
    active: "bg-warn-tint text-warn",
  },
];

/** Inline outcome setter (02_AppFlow §4.7). Toggling the active one clears to pending. */
export function OutcomeControl({
  value,
  onChange,
  disabled,
}: {
  value: string;
  onChange: (next: ProposalOutcome) => void;
  disabled?: boolean;
}) {
  return (
    <div
      className="inline-flex overflow-hidden rounded-sm border border-border"
      role="group"
      aria-label="Set outcome"
    >
      {OPTIONS.map((o, i) => {
        const isActive = value === o.value;
        return (
          <button
            key={o.value}
            type="button"
            disabled={disabled}
            aria-pressed={isActive}
            onClick={() => onChange(isActive ? "pending" : o.value)}
            className={cn(
              "px-3 py-1.5 text-small transition-colors disabled:opacity-50",
              i > 0 && "border-l border-border",
              isActive
                ? o.active + " font-medium"
                : "bg-surface text-text-muted hover:bg-surface-2 hover:text-text",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
