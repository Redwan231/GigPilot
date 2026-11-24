// Minimal token-based placeholder so P3-1 design tokens resolve on a page.
// The full landing (02_AppFlow §4.1) is built alongside the auth screens (P3-5).
export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-3 bg-bg p-8 text-text">
      <h1 className="text-h1 text-accent">GigPilot</h1>
      <p className="text-small text-text-muted">
        AI co-pilot for freelancers — discover, score, draft.
      </p>
    </main>
  );
}
