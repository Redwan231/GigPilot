"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Trash2, ExternalLink } from "lucide-react";
import {
  Button,
  Card,
  Textarea,
  Skeleton,
  StatusBadge,
  ErrorState,
  Modal,
  useToast,
} from "@/components/ui";
import { OutcomeControl } from "@/components/feature/OutcomeControl";
import {
  useProposal,
  useUpdateProposal,
  useDeleteProposal,
  useJob,
} from "@/lib/api/hooks";
import type { ProposalOutcome } from "@/lib/api/types";

export default function ProposalDetailPage() {
  const { proposalId } = useParams<{ proposalId: string }>();
  const router = useRouter();
  const { toast } = useToast();

  const { data: proposal, isLoading, isError, refetch } = useProposal(proposalId);
  const { data: job } = useJob(proposal?.job_id ?? "", Boolean(proposal?.job_id));
  const update = useUpdateProposal();
  const del = useDeleteProposal();

  const [content, setContent] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    if (proposal) setContent(proposal.content);
  }, [proposal]);

  if (isLoading) {
    return (
      <div className="mx-auto flex max-w-3xl flex-col gap-4">
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }
  if (isError || !proposal) {
    return <ErrorState message="We couldn't load this proposal." onRetry={() => refetch()} />;
  }

  const dirty = content !== proposal.content;

  const save = () =>
    update.mutate(
      { id: proposalId, patch: { content } },
      {
        onSuccess: () => toast("Saved", "success"),
        onError: () => toast("Couldn't save.", "error"),
      },
    );

  const setOutcome = (outcome: ProposalOutcome) =>
    update.mutate(
      { id: proposalId, patch: { outcome } },
      { onError: () => toast("Couldn't update outcome.", "error") },
    );

  const doDelete = () =>
    del.mutate(proposalId, {
      onSuccess: () => {
        toast("Proposal deleted", "success");
        router.replace("/app/proposals");
      },
      onError: () => toast("Couldn't delete.", "error"),
    });

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <Button variant="ghost" size="sm" onClick={() => router.back()} className="self-start">
        ← Back to proposals
      </Button>

      <div className="flex flex-col gap-2">
        <h1 className="text-h1 text-text">{job ? job.title : "Proposal"}</h1>
        <div className="flex flex-wrap items-center gap-2 text-small text-text-muted">
          <StatusBadge status={proposal.outcome === "pending" ? proposal.status : proposal.outcome} />
          <span>· Created {new Date(proposal.created_at).toLocaleDateString()}</span>
          <span>· Updated {new Date(proposal.updated_at).toLocaleDateString()}</span>
          {job && (
            <Link
              href={`/app/jobs/${job.id}`}
              className="inline-flex items-center gap-1 text-accent hover:underline"
            >
              View job <ExternalLink className="h-3.5 w-3.5" aria-hidden />
            </Link>
          )}
        </div>
      </div>

      <Card className="flex flex-col gap-3">
        <h2 className="text-h3 text-text">Outcome</h2>
        <OutcomeControl
          value={proposal.outcome}
          onChange={setOutcome}
          disabled={update.isPending}
        />
      </Card>

      <Card className="flex flex-col gap-3">
        <h2 className="text-h3 text-text">Proposal text</h2>
        <Textarea
          label="Proposal text"
          hideLabel
          value={content}
          onChange={(e) => setContent(e.target.value)}
          rows={14}
          className="font-mono text-small"
        />
        <div className="flex items-center justify-between">
          <Button
            variant="danger"
            size="sm"
            onClick={() => setConfirmDelete(true)}
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden /> Delete
          </Button>
          <Button
            size="sm"
            onClick={save}
            disabled={!dirty}
            loading={update.isPending}
          >
            Save changes
          </Button>
        </div>
      </Card>

      <Modal
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title="Delete this proposal?"
        description="This can't be undone."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmDelete(false)}>
              Cancel
            </Button>
            <Button variant="danger" onClick={doDelete} loading={del.isPending}>
              Delete
            </Button>
          </>
        }
      />
    </div>
  );
}
