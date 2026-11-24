"use client";

import { useEffect, useState } from "react";
import { Trash2, Plus } from "lucide-react";
import {
  Button,
  Card,
  Input,
  Select,
  Textarea,
  Skeleton,
  Modal,
  useToast,
} from "@/components/ui";
import { TagInput } from "@/components/feature/TagInput";
import {
  useMe,
  useUpdateProfile,
  useSamples,
  useAddSample,
  useDeleteSample,
  useCredits,
} from "@/lib/api/hooks";
import { useAuth } from "@/lib/auth/context";
import { CATEGORIES, EXPERIENCE_LEVELS } from "@/lib/constants";
import { ApiError } from "@/lib/api/client";

type Tab = "profile" | "samples" | "plan" | "account";

const TABS: { id: Tab; label: string }[] = [
  { id: "profile", label: "Profile" },
  { id: "samples", label: "Samples" },
  { id: "plan", label: "Plan & Credits" },
  { id: "account", label: "Account" },
];

function ProfileTab() {
  const { data: me, isLoading } = useMe();
  const update = useUpdateProfile();
  const { toast } = useToast();

  const [displayName, setDisplayName] = useState("");
  const [category, setCategory] = useState("");
  const [skills, setSkills] = useState<string[]>([]);
  const [level, setLevel] = useState("");
  const [rate, setRate] = useState("");
  const [bio, setBio] = useState("");

  useEffect(() => {
    if (me?.profile) {
      setDisplayName(me.profile.display_name ?? "");
      setCategory(me.profile.primary_category ?? "");
      setSkills(me.profile.skills ?? []);
      setLevel(me.profile.experience_level ?? "");
      setRate(me.profile.hourly_rate ?? "");
      setBio(me.profile.bio ?? "");
    }
  }, [me]);

  if (isLoading) return <Skeleton className="h-96 w-full" />;

  const save = () =>
    update.mutate(
      {
        display_name: displayName,
        primary_category: category,
        skills,
        experience_level: level,
        hourly_rate: rate ? Number(rate) : null,
        bio: bio || null,
      },
      {
        onSuccess: () => toast("Profile saved", "success"),
        onError: () => toast("Couldn't save profile.", "error"),
      },
    );

  return (
    <Card className="flex max-w-xl flex-col gap-4">
      <Input
        label="Display name"
        value={displayName}
        onChange={(e) => setDisplayName(e.target.value)}
      />
      <Select
        label="Primary category"
        placeholder="Select…"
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
        label="Hourly rate (USD)"
        type="number"
        min={0}
        value={rate}
        onChange={(e) => setRate(e.target.value)}
      />
      <Textarea
        label="Bio (optional)"
        value={bio}
        onChange={(e) => setBio(e.target.value)}
        rows={3}
      />
      <Button onClick={save} loading={update.isPending} className="self-start">
        Save profile
      </Button>
    </Card>
  );
}

function SamplesTab() {
  const { data: samples, isLoading } = useSamples();
  const add = useAddSample();
  const del = useDeleteSample();
  const { toast } = useToast();
  const [draft, setDraft] = useState("");

  if (isLoading) return <Skeleton className="h-64 w-full" />;

  const count = samples?.length ?? 0;
  const canAdd = count < 5 && draft.trim().length > 0;

  const onAdd = () =>
    add.mutate(draft.trim(), {
      onSuccess: () => {
        setDraft("");
        toast("Sample added — re-embedded for voice matching", "success");
      },
      onError: (e) =>
        toast(
          e instanceof ApiError ? e.message : "Couldn't add sample.",
          "error",
        ),
    });

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      <p className="text-small text-text-muted">
        {count}/5 samples. GigPilot drafts in your voice from these; adding or
        removing one re-embeds your voice profile.
      </p>
      {samples?.map((s) => (
        <Card key={s.id} className="flex items-start justify-between gap-3">
          <p className="line-clamp-3 flex-1 text-small text-text-muted">
            {s.content}
          </p>
          <button
            onClick={() =>
              del.mutate(s.id, {
                onSuccess: () => toast("Sample removed", "success"),
                onError: () => toast("Couldn't remove sample.", "error"),
              })
            }
            aria-label="Delete sample"
            className="shrink-0 text-text-muted hover:text-danger"
          >
            <Trash2 className="h-4 w-4" aria-hidden />
          </button>
        </Card>
      ))}
      {count < 5 ? (
        <Card className="flex flex-col gap-3">
          <Textarea
            label="Add a writing sample"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Paste a past proposal…"
            rows={4}
          />
          <Button
            onClick={onAdd}
            disabled={!canAdd}
            loading={add.isPending}
            className="self-start"
          >
            <Plus className="h-4 w-4" aria-hidden /> Add sample
          </Button>
        </Card>
      ) : (
        <p className="text-small text-text-muted">
          You&apos;ve reached the maximum of 5 samples.
        </p>
      )}
    </div>
  );
}

function PlanTab() {
  const { data: credits, isLoading } = useCredits();
  const [upgradeOpen, setUpgradeOpen] = useState(false);

  if (isLoading) return <Skeleton className="h-48 w-full" />;

  return (
    <Card className="flex max-w-md flex-col gap-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-caption text-text-muted">Current plan</p>
          <p className="text-h2 capitalize text-text">{credits?.tier ?? "—"}</p>
        </div>
        <Button variant="secondary" onClick={() => setUpgradeOpen(true)}>
          Upgrade
        </Button>
      </div>
      <div className="flex items-center justify-between text-small">
        <span className="text-text-muted">Drafts remaining</span>
        <span className="tabular-nums text-text">
          {credits ? `${credits.drafts_remaining} / ${credits.drafts_quota}` : "—"}
        </span>
      </div>
      {credits?.period_end && (
        <div className="flex items-center justify-between text-small">
          <span className="text-text-muted">Resets</span>
          <span className="text-text">{credits.period_end}</span>
        </div>
      )}
      <Modal
        open={upgradeOpen}
        onClose={() => setUpgradeOpen(false)}
        title="Upgrade coming soon"
        description="Payments aren't part of this preview."
        footer={
          <Button onClick={() => setUpgradeOpen(false)}>Got it</Button>
        }
      >
        <p className="text-small text-text-muted">
          Pro (500 drafts/month) will be available once billing ships. For now,
          enjoy the Free tier.
        </p>
      </Modal>
    </Card>
  );
}

function AccountTab() {
  const { user, logout } = useAuth();
  return (
    <div className="flex max-w-md flex-col gap-4">
      <Card className="flex items-center justify-between">
        <div>
          <p className="text-caption text-text-muted">Signed in as</p>
          <p className="text-small text-text">{user?.email}</p>
        </div>
        <Button variant="secondary" onClick={() => logout()}>
          Log out
        </Button>
      </Card>
      <Card className="flex flex-col gap-2">
        <h3 className="text-h3 text-text">Change password</h3>
        <p className="text-small text-text-muted">
          Password changes aren&apos;t available in this preview.
        </p>
        <Button variant="secondary" disabled className="self-start">
          Change password
        </Button>
      </Card>
      <Card className="flex flex-col gap-2 border-danger/40">
        <h3 className="text-h3 text-danger">Delete account</h3>
        <p className="text-small text-text-muted">
          Account deletion isn&apos;t available in this preview.
        </p>
        <Button variant="danger" disabled className="self-start">
          Delete account
        </Button>
      </Card>
    </div>
  );
}

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>("profile");
  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-h1 text-text">Settings</h1>
      <div className="flex gap-1 border-b border-border" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={
              "border-b-2 px-4 py-2 text-small " +
              (tab === t.id
                ? "border-accent font-medium text-accent"
                : "border-transparent text-text-muted hover:text-text")
            }
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "profile" && <ProfileTab />}
      {tab === "samples" && <SamplesTab />}
      {tab === "plan" && <PlanTab />}
      {tab === "account" && <AccountTab />}
    </div>
  );
}
