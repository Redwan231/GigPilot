"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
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
import { api, ApiError } from "@/lib/api/client";
import { setAccessToken } from "@/lib/api/token-store";
import type { TokenResponse } from "@/lib/api/types";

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
  const { user, setUser, logout } = useAuth();
  const router = useRouter();
  const { toast } = useToast();

  // Change password
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  // Delete account
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [delPassword, setDelPassword] = useState("");
  const [delBusy, setDelBusy] = useState(false);

  const changePassword = async () => {
    setPwError(null);
    if (next.length < 8 || !/\d/.test(next)) {
      setPwError("New password must be at least 8 characters and contain a number.");
      return;
    }
    if (next !== confirm) {
      setPwError("Passwords don't match.");
      return;
    }
    setPwBusy(true);
    try {
      const res = await api.post<TokenResponse>("/auth/change-password", {
        current_password: current,
        new_password: next,
      });
      setAccessToken(res.access_token);
      setCurrent("");
      setNext("");
      setConfirm("");
      toast("Password changed — other devices signed out.", "success");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401)
        setPwError("Current password is incorrect.");
      else setPwError("Couldn't change password.");
    } finally {
      setPwBusy(false);
    }
  };

  const deleteAccount = async () => {
    setDelBusy(true);
    try {
      await api.post("/auth/delete-account", { password: delPassword });
      setAccessToken(null);
      setUser(null);
      toast("Your account has been deleted.", "success");
      router.replace("/");
    } catch (e) {
      toast(
        e instanceof ApiError && e.status === 401
          ? "Password is incorrect."
          : "Couldn't delete account.",
        "error",
      );
      setDelBusy(false);
    }
  };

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

      <Card className="flex flex-col gap-3">
        <h3 className="text-h3 text-text">Change password</h3>
        <Input
          label="Current password"
          type="password"
          autoComplete="current-password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
        />
        <Input
          label="New password"
          type="password"
          autoComplete="new-password"
          helper="At least 8 characters, including a number"
          value={next}
          onChange={(e) => setNext(e.target.value)}
        />
        <Input
          label="Confirm new password"
          type="password"
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={pwError ?? undefined}
        />
        <Button
          onClick={changePassword}
          loading={pwBusy}
          disabled={!current || !next || !confirm}
          className="self-start"
        >
          Change password
        </Button>
      </Card>

      <Card className="flex flex-col gap-2">
        <h3 className="text-h3 text-danger">Delete account</h3>
        <p className="text-small text-text-muted">
          Permanently deletes your profile, samples, proposals and history. This
          can&apos;t be undone.
        </p>
        <Button
          variant="danger"
          onClick={() => setDeleteOpen(true)}
          className="self-start"
        >
          Delete account
        </Button>
      </Card>

      <Modal
        open={deleteOpen}
        onClose={() => {
          setDeleteOpen(false);
          setDelPassword("");
        }}
        title="Delete your account?"
        description="This permanently removes all your data and can't be undone."
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => {
                setDeleteOpen(false);
                setDelPassword("");
              }}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={deleteAccount}
              loading={delBusy}
              disabled={!delPassword}
            >
              Delete account
            </Button>
          </>
        }
      >
        <Input
          label="Confirm your password"
          type="password"
          autoComplete="current-password"
          value={delPassword}
          onChange={(e) => setDelPassword(e.target.value)}
        />
      </Modal>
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
