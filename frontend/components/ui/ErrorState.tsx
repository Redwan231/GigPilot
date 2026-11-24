"use client";

import { AlertTriangle } from "lucide-react";
import { Button } from "./Button";

/**
 * Inline error card with a human message + Retry (02_AppFlow §2).
 * Never a raw stack trace.
 */
export function ErrorState({
  title = "Something went wrong",
  message = "We couldn't load this. Please try again.",
  onRetry,
}: {
  title?: string;
  message?: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center gap-3 rounded-md border border-border bg-surface px-6 py-10 text-center"
    >
      <AlertTriangle className="h-7 w-7 text-danger" aria-hidden />
      <h3 className="text-h3 text-text">{title}</h3>
      <p className="max-w-[46ch] text-small text-text-muted">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}
