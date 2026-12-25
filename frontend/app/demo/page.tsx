"use client";

// P3-2 acceptance: a storybook-less demo page that renders every component state.
// Dev/verification aid; not part of the user-facing route map (02_AppFlow §1).
import { useState } from "react";
import { Briefcase } from "lucide-react";
import {
  Button,
  Input,
  Textarea,
  Select,
  Card,
  PlatformBadge,
  StatusBadge,
  ScoreChip,
  Modal,
  ToastProvider,
  useToast,
  Skeleton,
  EmptyState,
  ErrorState,
} from "@/components/ui";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-h2 text-text">{title}</h2>
      <div className="flex flex-wrap items-start gap-3">{children}</div>
    </section>
  );
}

function ToastButtons() {
  const { toast } = useToast();
  return (
    <>
      <Button variant="secondary" onClick={() => toast("Saved successfully", "success")}>
        Success toast
      </Button>
      <Button variant="secondary" onClick={() => toast("Something failed", "error")}>
        Error toast
      </Button>
      <Button variant="secondary" onClick={() => toast("Heads up", "info")}>
        Info toast
      </Button>
    </>
  );
}

export default function DemoPage() {
  const [modalOpen, setModalOpen] = useState(false);
  return (
    <ToastProvider>
      <main className="mx-auto flex max-w-content flex-col gap-10 p-6">
        <h1 className="text-h1 text-text"><span className="text-brand-orange">GigPilot</span> UI — component states</h1>

        <Section title="Buttons">
          <Button>Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Button loading>Loading</Button>
          <Button disabled>Disabled</Button>
          <Button size="sm">Small</Button>
        </Section>

        <Section title="Inputs">
          <div className="w-64">
            <Input label="Email" placeholder="you@example.com" />
          </div>
          <div className="w-64">
            <Input label="Password" type="password" helper="Min 8 chars, 1 number" />
          </div>
          <div className="w-64">
            <Input label="With error" defaultValue="bad" error="That value is invalid" />
          </div>
          <div className="w-64">
            <Input label="Disabled" disabled defaultValue="locked" />
          </div>
          <div className="w-64">
            <Select
              label="Experience"
              placeholder="Select…"
              options={[
                { value: "junior", label: "Junior" },
                { value: "mid", label: "Mid" },
                { value: "senior", label: "Senior" },
              ]}
            />
          </div>
          <div className="w-64">
            <Textarea label="Bio" placeholder="Tell us about your work…" />
          </div>
        </Section>

        <Section title="Badges & score chips">
          <PlatformBadge platform="remoteok" />
          <StatusBadge status="draft" />
          <StatusBadge status="used" />
          <StatusBadge status="won" />
          <StatusBadge status="lost" />
          <StatusBadge status="no_response" />
          <ScoreChip score={42} />
          <ScoreChip score={61} />
          <ScoreChip score={88} />
          <ScoreChip score={88} size="lg" />
        </Section>

        <Section title="Card">
          <Card className="w-72">
            <h3 className="text-h3 text-text">Static card</h3>
            <p className="text-small text-text-muted">Body content inside a card.</p>
          </Card>
          <Card interactive className="w-72">
            <h3 className="text-h3 text-text">Interactive card</h3>
            <p className="text-small text-text-muted">Hover for accent border.</p>
          </Card>
        </Section>

        <Section title="Skeleton (loading)">
          <div className="w-72 space-y-2">
            <Skeleton className="h-5 w-1/2" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-3/4" />
          </div>
        </Section>

        <Section title="Empty / error states">
          <div className="w-80">
            <EmptyState
              icon={Briefcase}
              title="No jobs yet"
              description="We're fetching fresh jobs — check back soon."
              action={<Button size="sm">Refresh</Button>}
            />
          </div>
          <div className="w-80">
            <ErrorState onRetry={() => undefined} />
          </div>
        </Section>

        <Section title="Modal & toasts">
          <Button onClick={() => setModalOpen(true)}>Open modal</Button>
          <ToastButtons />
        </Section>

        <Modal
          open={modalOpen}
          onClose={() => setModalOpen(false)}
          title="Confirm action"
          description="This is a confirm dialog with trapped focus and Esc to close."
          footer={
            <>
              <Button variant="secondary" onClick={() => setModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="danger" onClick={() => setModalOpen(false)}>
                Confirm
              </Button>
            </>
          }
        >
          <p className="text-small text-text-muted">Dialog body content.</p>
        </Modal>
      </main>
    </ToastProvider>
  );
}
