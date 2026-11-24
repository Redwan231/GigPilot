"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Trash2, AlertTriangle } from "lucide-react";
import {
  Button,
  Input,
  Select,
  Textarea,
  Card,
  useToast,
} from "@/components/ui";
import { TagInput } from "@/components/feature/TagInput";
import { useAuth } from "@/lib/auth/context";
import { api } from "@/lib/api/client";
import { ApiError } from "@/lib/api/client";
import type { MeResponse } from "@/lib/api/types";
import { CATEGORIES, EXPERIENCE_LEVELS, TONES, LENGTHS } from "@/lib/constants";

type Step = 1 | 2 | 3;

export default function OnboardingPage() {
  const { user, loading, setUser } = useAuth();
  const router = useRouter();
  const { toast } = useToast();

  // Already complete → straight to the app.
  useEffect(() => {
    if (!loading && user?.profile_complete) router.replace("/app");
  }, [loading, user, router]);

  const [step, setStep] = useState<Step>(1);
  const [submitting, setSubmitting] = useState(false);

  // Step 1
  const [displayName, setDisplayName] = useState("");
  const [category, setCategory] = useState("");
  const [skills, setSkills] = useState<string[]>([]);
  const [level, setLevel] = useState("");
  const [rate, setRate] = useState("");
  const [step1Error, setStep1Error] = useState<string | null>(null);

  // Step 2
  const [samples, setSamples] = useState<string[]>(["", ""]);
  const [skipped, setSkipped] = useState(false);

  // Step 3 (only if skipped)
  const [tone, setTone] = useState("friendly");
  const [length, setLength] = useState("medium");
  const [greeting, setGreeting] = useState("");

  const filledSamples = useMemo(
    () => samples.map((s) => s.trim()).filter(Boolean),
    [samples],
  );

  const validateStep1 = (): boolean => {
    if (!displayName.trim()) return fail("Display name is required.");
    if (!category) return fail("Pick a primary category.");
    if (skills.length < 3) return fail("Add at least 3 skills.");
    if (!level) return fail("Select your experience level.");
    setStep1Error(null);
    return true;
  };
  const fail = (m: string) => {
    setStep1Error(m);
    return false;
  };

  const next = () => {
    if (step === 1 && !validateStep1()) return;
    if (step === 2) {
      // If they provided samples, finish from here; otherwise go to step 3.
      if (filledSamples.length > 0) return finish();
      if (skipped) return setStep(3);
      return; // must either add samples or explicitly skip
    }
    setStep((s) => (s + 1) as Step);
  };

  const back = () => setStep((s) => (s > 1 ? ((s - 1) as Step) : s));

  async function finish() {
    setSubmitting(true);
    try {
      const usedSamples = filledSamples.length > 0;
      const patch: Record<string, unknown> = {
        display_name: displayName.trim(),
        primary_category: category,
        skills,
        experience_level: level,
      };
      if (rate.trim()) patch.hourly_rate = Number(rate);
      if (!usedSamples) {
        // Cold-start style fallback (02_AppFlow §4.4 step 3).
        patch.style_tone = tone;
        patch.style_length = length;
        if (greeting.trim()) patch.style_greeting = greeting.trim();
      }
      const me = await api.patch<MeResponse>("/me/profile", patch);

      if (usedSamples) {
        for (const content of filledSamples.slice(0, 5)) {
          await api.post("/me/samples", { source_type: "paste", content });
        }
      }

      setUser({
        id: me.id,
        email: me.email,
        profile_complete: me.profile_complete,
      });
      toast("You're all set!", "success");
      router.replace("/app");
    } catch (e) {
      const msg =
        e instanceof ApiError ? e.message : "Couldn't save. Please try again.";
      toast(msg, "error");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading || user?.profile_complete) return null;

  const totalSteps = skipped || filledSamples.length === 0 ? 3 : 2;

  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col gap-6 px-4 py-10">
      <div>
        <div className="mb-2 flex items-center justify-between text-caption text-text-muted">
          <span>Set up your profile</span>
          <span>
            Step {step} of {totalSteps}
          </span>
        </div>
        <div
          className="h-1.5 w-full overflow-hidden rounded-full bg-surface-2"
          role="progressbar"
          aria-valuenow={step}
          aria-valuemin={1}
          aria-valuemax={totalSteps}
        >
          <div
            className="h-full rounded-full bg-accent transition-all"
            style={{ width: `${(step / totalSteps) * 100}%` }}
          />
        </div>
      </div>

      <Card>
        {step === 1 && (
          <div className="flex flex-col gap-4">
            <h1 className="text-h2 text-text">Profile basics</h1>
            <Input
              label="Display name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Jane Developer"
            />
            <Select
              label="Primary category"
              placeholder="Select a category…"
              options={CATEGORIES}
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            />
            <TagInput
              label="Skills (at least 3)"
              value={skills}
              onChange={setSkills}
              helper={`${skills.length} added`}
            />
            <Select
              label="Experience level"
              placeholder="Select…"
              options={EXPERIENCE_LEVELS}
              value={level}
              onChange={(e) => setLevel(e.target.value)}
            />
            <Input
              label="Hourly rate (USD, optional)"
              type="number"
              min={0}
              value={rate}
              onChange={(e) => setRate(e.target.value)}
              placeholder="50"
            />
            {step1Error && (
              <p role="alert" className="text-small text-danger">
                {step1Error}
              </p>
            )}
          </div>
        )}

        {step === 2 && (
          <div className="flex flex-col gap-4">
            <h1 className="text-h2 text-text">Writing samples</h1>
            <p className="text-small text-text-muted">
              Paste 2–5 past proposals or writing samples. GigPilot drafts in
              your voice from these.
            </p>
            {samples.map((s, i) => (
              <div key={i} className="relative">
                <Textarea
                  label={`Sample ${i + 1}`}
                  value={s}
                  onChange={(e) =>
                    setSamples((prev) =>
                      prev.map((x, idx) => (idx === i ? e.target.value : x)),
                    )
                  }
                  placeholder="Paste a past proposal…"
                  rows={4}
                />
                {samples.length > 1 && (
                  <button
                    type="button"
                    onClick={() =>
                      setSamples((prev) => prev.filter((_, idx) => idx !== i))
                    }
                    aria-label={`Remove sample ${i + 1}`}
                    className="absolute right-0 top-0 text-text-muted hover:text-danger"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden />
                  </button>
                )}
              </div>
            ))}
            {samples.length < 5 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setSamples((p) => [...p, ""])}
                className="self-start"
              >
                + Add another sample
              </Button>
            )}
            {skipped && (
              <p className="flex items-center gap-2 rounded-sm bg-warn-tint px-3 py-2 text-small text-warn">
                <AlertTriangle className="h-4 w-4" aria-hidden />
                Drafts won&apos;t be voice-matched until you add samples.
              </p>
            )}
          </div>
        )}

        {step === 3 && (
          <div className="flex flex-col gap-4">
            <h1 className="text-h2 text-text">Style questionnaire</h1>
            <p className="text-small text-text-muted">
              Since you skipped samples, tell us how your proposals should read.
            </p>
            <Select
              label="Tone"
              options={TONES}
              value={tone}
              onChange={(e) => setTone(e.target.value)}
            />
            <Select
              label="Proposal length"
              options={LENGTHS}
              value={length}
              onChange={(e) => setLength(e.target.value)}
            />
            <Input
              label="Greeting style (optional)"
              value={greeting}
              onChange={(e) => setGreeting(e.target.value)}
              placeholder="Hi there,"
            />
          </div>
        )}
      </Card>

      <div className="flex items-center justify-between">
        <Button
          variant="ghost"
          onClick={back}
          disabled={step === 1 || submitting}
        >
          Back
        </Button>
        <div className="flex gap-2">
          {step === 2 && filledSamples.length === 0 && !skipped && (
            <Button variant="secondary" onClick={() => setSkipped(true)}>
              I&apos;ll do this later
            </Button>
          )}
          {step === 3 ? (
            <Button onClick={finish} loading={submitting}>
              Finish
            </Button>
          ) : step === 2 && filledSamples.length > 0 ? (
            <Button onClick={finish} loading={submitting}>
              Finish
            </Button>
          ) : (
            <Button
              onClick={next}
              disabled={step === 2 && filledSamples.length === 0 && !skipped}
            >
              Continue
            </Button>
          )}
        </div>
      </div>
    </main>
  );
}
