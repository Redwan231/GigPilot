"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui";

/** Route-segment error boundary (02_AppFlow §2). Human message, never a stack trace. */
export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // eslint-disable-next-line no-console
    console.error(error);
  }, [error]);

  return (
    <main className="flex min-h-[60vh] flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-h2 text-text">Something went wrong</h1>
      <p className="max-w-[46ch] text-small text-text-muted">
        An unexpected error occurred. You can try again.
      </p>
      <Button onClick={reset}>Try again</Button>
    </main>
  );
}
