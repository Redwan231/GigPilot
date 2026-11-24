import Link from "next/link";
import { Button } from "@/components/ui";

export default function NotFound() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-bg px-4 text-center">
      <p className="text-display text-accent">404</p>
      <h1 className="text-h2 text-text">Page not found</h1>
      <p className="max-w-[40ch] text-small text-text-muted">
        The page you&apos;re looking for doesn&apos;t exist or has moved.
      </p>
      <Link href="/app">
        <Button>Back to app</Button>
      </Link>
    </main>
  );
}
