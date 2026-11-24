"use client";

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { api } from "./client";
import type {
  CreditsResponse,
  DraftResponse,
  JobDetail,
  JobFilters,
  JobList,
  MeResponse,
  Proposal,
  ProposalList,
  ProfilePatch,
  ReasoningResponse,
  Sample,
  ScoreResponse,
  StatsResponse,
} from "./types";

export const qk = {
  me: ["me"] as const,
  credits: ["credits"] as const,
  stats: ["stats"] as const,
  samples: ["samples"] as const,
  jobs: (f: JobFilters) => ["jobs", f] as const,
  job: (id: string) => ["job", id] as const,
  proposals: (f: { status?: string; outcome?: string }) =>
    ["proposals", f] as const,
  proposal: (id: string) => ["proposal", id] as const,
};

function queryString(params: Record<string, unknown>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

// ---- me / profile / credits / stats ---------------------------------------

export function useMe(enabled = true) {
  return useQuery({
    queryKey: qk.me,
    queryFn: () => api.get<MeResponse>("/me"),
    enabled,
  });
}

export function useCredits(enabled = true) {
  return useQuery({
    queryKey: qk.credits,
    queryFn: () => api.get<CreditsResponse>("/me/credits"),
    enabled,
  });
}

export function useStats(enabled = true) {
  return useQuery({
    queryKey: qk.stats,
    queryFn: () => api.get<StatsResponse>("/me/stats"),
    enabled,
  });
}

export function useUpdateProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: ProfilePatch) =>
      api.patch<MeResponse>("/me/profile", patch),
    onSuccess: (data) => {
      qc.setQueryData(qk.me, data);
    },
  });
}

// ---- writing samples -------------------------------------------------------

export function useSamples(enabled = true) {
  return useQuery({
    queryKey: qk.samples,
    queryFn: () => api.get<Sample[]>("/me/samples"),
    enabled,
  });
}

export function useAddSample() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (content: string) =>
      api.post<Sample>("/me/samples", { source_type: "paste", content }),
    onSuccess: () => qc.invalidateQueries({ queryKey: qk.samples }),
  });
}

export function useDeleteSample() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.del<void>(`/me/samples/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: qk.samples }),
  });
}

// ---- jobs ------------------------------------------------------------------

export function useJobs(filters: JobFilters) {
  return useInfiniteQuery({
    queryKey: qk.jobs(filters),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      api.get<JobList>(
        `/jobs${queryString({ ...filters, cursor: pageParam })}`,
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useJob(id: string, enabled = true) {
  return useQuery({
    queryKey: qk.job(id),
    queryFn: () => api.get<JobDetail>(`/jobs/${id}`),
    enabled,
  });
}

export function useScoreJob() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) =>
      api.post<ScoreResponse>(`/jobs/${jobId}/score`),
    onSuccess: (_data, jobId) => {
      qc.invalidateQueries({ queryKey: qk.job(jobId) });
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
}

export function useScoreWhy() {
  return useMutation({
    mutationFn: (jobId: string) =>
      api.get<ReasoningResponse>(`/jobs/${jobId}/score/why`),
  });
}

export function useDraft() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) =>
      api.post<DraftResponse>(`/jobs/${jobId}/draft`),
    onSuccess: () => qc.invalidateQueries({ queryKey: qk.credits }),
  });
}

// ---- proposals -------------------------------------------------------------

export function useProposals(filters: { status?: string; outcome?: string }) {
  return useInfiniteQuery({
    queryKey: qk.proposals(filters),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      api.get<ProposalList>(
        `/proposals${queryString({ ...filters, cursor: pageParam })}`,
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useProposal(id: string, enabled = true) {
  return useQuery({
    queryKey: qk.proposal(id),
    queryFn: () => api.get<Proposal>(`/proposals/${id}`),
    enabled,
  });
}

export function useCreateProposal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      job_id: string;
      content: string;
      voice_matched?: boolean;
    }) => api.post<Proposal>("/proposals", body),
    onSuccess: (_d, vars) => {
      qc.invalidateQueries({ queryKey: ["proposals"] });
      qc.invalidateQueries({ queryKey: qk.job(vars.job_id) });
    },
  });
}

export function useUpdateProposal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      patch,
    }: {
      id: string;
      patch: { content?: string; status?: string; outcome?: string };
    }) => api.patch<Proposal>(`/proposals/${id}`, patch),
    onSuccess: (data) => {
      qc.setQueryData(qk.proposal(data.id), data);
      qc.invalidateQueries({ queryKey: ["proposals"] });
      qc.invalidateQueries({ queryKey: qk.stats });
    },
  });
}

export function useDeleteProposal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.del<void>(`/proposals/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["proposals"] });
      qc.invalidateQueries({ queryKey: qk.stats });
    },
  });
}
