"use client";

import { useState } from "react";
import Link from "next/link";
import { FileText } from "lucide-react";
import {
  Button,
  Card,
  Select,
  Skeleton,
  StatusBadge,
  PlatformBadge,
  EmptyState,
  ErrorState,
  useToast,
} from "@/components/ui";
import { OutcomeControl } from "@/components/feature/OutcomeControl";
import {
  useProposals,
  useUpdateProposal,
  useJob,
} from "@/lib/api/hooks";
import { timeAgo } from "@/lib/utils";
import type { Proposal, ProposalOutcome } from "@/lib/api/types";

function ProposalRow({ p }: { p: Proposal }) {
  // §4.7 wants job title + platform; ProposalOut only carries job_id, so we
  // resolve the linked job here (cached per id). See flag in P3-10.
  const { data: job } = useJob(p.job_id);
  const update = useUpdateProposal();
  const { toast } = useToast();

  const setOutcome = (outcome: ProposalOutcome) =>
    update.mutate(
      { id: p.id, patch: { outcome } },
      { onError: () => toast("Couldn't update outcome.", "error") },
    );

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Link
            href={`/app/proposals/${p.id}`}
            className="line-clamp-1 text-h3 text-text hover:text-accent"
          >
            {job ? job.title : "Proposal"}
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-small text-text-muted">
            {job && <PlatformBadge platform={job.platform} />}
            <span>· {timeAgo(p.created_at)}</span>
            <StatusBadge status={p.outcome === "pending" ? p.status : p.outcome} />
          </div>
        </div>
      </div>
      <p className="line-clamp-2 text-small text-text-muted">{p.content}</p>
      <OutcomeControl
        value={p.outcome}
        onChange={setOutcome}
        disabled={update.isPending}
      />
    </Card>
  );
}

export default function ProposalsPage() {
  const [status, setStatus] = useState<string>("");
  const {
    data,
    isLoading,
    isError,
    refetch,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useProposals(status ? { status } : {});

  const proposals = data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-h1 text-text">Proposals</h1>
        <Select
          hideLabel
          label="Status"
          placeholder="All"
          options={[
            { value: "", label: "All" },
            { value: "used", label: "Used" },
            { value: "draft", label: "Draft" },
          ]}
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="w-40"
        />
      </div>

      {isLoading ? (
        <div className="flex flex-col gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Card key={i}>
              <Skeleton className="h-5 w-1/2" />
              <Skeleton className="mt-2 h-4 w-full" />
            </Card>
          ))}
        </div>
      ) : isError ? (
        <ErrorState message="We couldn't load your proposals." onRetry={() => refetch()} />
      ) : proposals.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No proposals yet"
          description="Find a job and generate your first draft to get started."
          action={
            <Link href="/app">
              <Button size="sm">Browse jobs</Button>
            </Link>
          }
        />
      ) : (
        <div className="flex flex-col gap-4">
          {proposals.map((p) => (
            <ProposalRow key={p.id} p={p} />
          ))}
          {hasNextPage && (
            <Button
              variant="secondary"
              onClick={() => fetchNextPage()}
              loading={isFetchingNextPage}
              className="self-center"
            >
              Load more
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
