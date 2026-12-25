import Link from "next/link";
import { Compass, PenLine, TrendingUp, Check } from "lucide-react";
import { Button, Card } from "@/components/ui";

// Landing (02_AppFlow §4.1). Static, no data fetch. Middleware sends authed
// visitors on to /app; this page drives signup.

const valueProps = [
  {
    icon: Compass,
    title: "Discover",
    body: "Fresh remote gigs aggregated from multiple job boards, deduped and normalized.",
  },
  {
    icon: PenLine,
    title: "Draft",
    body: "Proposals written in your voice from your own past writing — not generic AI filler.",
  },
  {
    icon: TrendingUp,
    title: "Learn",
    body: "Track outcomes and win-rate; scoring recalibrates to what actually wins you work.",
  },
];

const plans = [
  {
    name: "Free",
    price: "$0",
    features: ["30 drafts / month", "Job scoring", "Win-rate dashboard"],
    cta: "Get started",
    highlight: false,
  },
  {
    name: "Pro",
    price: "$12",
    period: "/mo",
    features: ["500 drafts / month", "Priority scoring", "Everything in Free"],
    cta: "Get started",
    highlight: true,
  },
];

export default function Home() {
  return (
    <div className="min-h-screen bg-bg text-text">
      <header className="mx-auto flex max-w-content items-center justify-between px-4 py-5">
        <span className="text-h3 font-bold text-brand-orange">GigPilot</span>
        <nav className="flex items-center gap-2">
          <Link href="/login">
            <Button variant="ghost" size="sm">
              Log in
            </Button>
          </Link>
          <Link href="/signup">
            <Button size="sm">Get started</Button>
          </Link>
        </nav>
      </header>

      <main className="mx-auto max-w-content px-4">
        {/* Hero */}
        <section className="flex flex-col items-center gap-5 py-16 text-center sm:py-24">
          <h1 className="max-w-[18ch] text-display text-text">
            Your freelance co-pilot, not another chatbot.
          </h1>
          <p className="max-w-[52ch] text-body text-text-muted">
            GigPilot finds the right gigs, scores how well they fit, and drafts
            proposals in your own voice — so you spend time winning work, not
            writing cover letters.
          </p>
          <div className="mt-2 flex gap-3">
            <Link href="/signup">
              <Button size="md">Get started free</Button>
            </Link>
            <Link href="/login">
              <Button variant="secondary" size="md">
                Log in
              </Button>
            </Link>
          </div>
        </section>

        {/* Value props */}
        <section className="grid gap-4 py-8 sm:grid-cols-3">
          {valueProps.map((v) => (
            <Card key={v.title}>
              <v.icon className="h-6 w-6 text-accent" aria-hidden />
              <h2 className="mt-3 text-h3 text-text">{v.title}</h2>
              <p className="mt-1 text-small text-text-muted">{v.body}</p>
            </Card>
          ))}
        </section>

        {/* Pricing */}
        <section className="py-16">
          <h2 className="mb-6 text-center text-h2 text-text">Simple pricing</h2>
          <div className="mx-auto grid max-w-2xl gap-4 sm:grid-cols-2">
            {plans.map((p) => (
              <Card
                key={p.name}
                className={
                  p.highlight ? "border-accent" : undefined
                }
              >
                <div className="flex items-baseline justify-between">
                  <h3 className="text-h3 text-text">{p.name}</h3>
                  <span className="text-h2 text-text">
                    {p.price}
                    {p.period && (
                      <span className="text-small text-text-muted">
                        {p.period}
                      </span>
                    )}
                  </span>
                </div>
                <ul className="mt-4 flex flex-col gap-2">
                  {p.features.map((f) => (
                    <li
                      key={f}
                      className="flex items-center gap-2 text-small text-text-muted"
                    >
                      <Check className="h-4 w-4 text-accent" aria-hidden />
                      {f}
                    </li>
                  ))}
                </ul>
                <Link href="/signup" className="mt-6 block">
                  <Button
                    variant={p.highlight ? "primary" : "secondary"}
                    className="w-full"
                  >
                    {p.cta}
                  </Button>
                </Link>
              </Card>
            ))}
          </div>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto max-w-content px-4 py-6 text-center text-small text-text-muted">
          <span className="text-brand-orange">GigPilot</span> — AI co-pilot for freelancers.
        </div>
      </footer>
    </div>
  );
}
