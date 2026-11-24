"use client";

import { useState } from "react";
import { Briefcase, RotateCcw } from "lucide-react";
import {
  Button,
  Card,
  Input,
  Select,
  Skeleton,
  EmptyState,
  ErrorState,
  useToast,
} from "@/components/ui";
import { JobCard } from "@/components/feature/JobCard";
import { useJobs, useScoreJob } from "@/lib/api/hooks";
import { ApiError } from "@/lib/api/client";
import type { JobFilters } from "@/lib/api/types";
import { PLATFORMS, CATEGORIES } from "@/lib/constants";

const EMPTY: JobFilters = { sort: "newest" };

function FilterRail({
  filters,
  setFilters,
  onReset,
}: {
  filters: JobFilters;
  setFilters: (f: JobFilters) => void;
  onReset: () => void;
}) {
  const set = (patch: Partial<JobFilters>) => setFilters({ ...filters, ...patch });
  return (
    <Card className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h2 className="text-h3 text-text">Filters</h2>
        <Button variant="ghost" size="sm" onClick={onReset}>
          <RotateCcw className="h-3.5 w-3.5" aria-hidden /> Reset
        </Button>
      </div>
      <Select
        label="Platform"
        placeholder="All platforms"
        options={PLATFORMS}
        value={filters.platform ?? ""}
        onChange={(e) => set({ platform: e.target.value || undefined })}
      />
      <Select
        label="Category"
        placeholder="All categories"
        options={CATEGORIES}
        value={filters.category ?? ""}
        onChange={(e) => set({ category: e.target.value || undefined })}
      />
      <Input
        label="Skill"
        placeholder="e.g. react"
        value={filters.skill ?? ""}
        onChange={(e) => set({ skill: e.target.value || undefined })}
      />
      <div className="flex gap-2">
        <Input
          label="Budget min"
          type="number"
          min={0}
          value={filters.budget_min ?? ""}
          onChange={(e) =>
            set({ budget_min: e.target.value ? Number(e.target.value) : undefined })
          }
        />
        <Input
          label="Budget max"
          type="number"
          min={0}
          value={filters.budget_max ?? ""}
          onChange={(e) =>
            set({ budget_max: e.target.value ? Number(e.target.value) : undefined })
          }
        />
      </div>
      <Input
        label="Min score"
        type="number"
        min={0}
        max={100}
        value={filters.min_score ?? ""}
        onChange={(e) =>
          set({ min_score: e.target.value ? Number(e.target.value) : undefined })
        }
      />
    </Card>
  );
}

export default function FeedPage() {
  const [filters, setFilters] = useState<JobFilters>(EMPTY);
  const [scoringId, setScoringId] = useState<string | null>(null);
  const { toast } = useToast();

  const {
    data,
    isLoading,
    isError,
    refetch,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useJobs(filters);

  const scoreJob = useScoreJob();

  const jobs = data?.pages.flatMap((p) => p.items) ?? [];
  const hasActiveFilters = Object.keys(filters).some(
    (k) => k !== "sort" && filters[k as keyof JobFilters] !== undefined,
  );

  const handleScore = (id: string) => {
    setScoringId(id);
    scoreJob.mutate(id, {
      onError: (e) => {
        if (e instanceof ApiError && e.status === 429) {
          toast(e.message, "error");
        } else if (e instanceof ApiError && e.status === 400) {
          toast("Complete your profile before scoring jobs.", "error");
        } else {
          toast("Scoring failed. Please try again.", "error");
        }
      },
      onSettled: () => setScoringId(null),
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-h1 text-text">Job feed</h1>
        <Select
          hideLabel
          label="Sort"
          options={[
            { value: "newest", label: "Newest" },
            { value: "score", label: "Best match" },
          ]}
          value={filters.sort ?? "newest"}
          onChange={(e) =>
            setFilters({ ...filters, sort: e.target.value as "newest" | "score" })
          }
          className="w-40"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
        <div className="lg:sticky lg:top-20 lg:self-start">
          <FilterRail
            filters={filters}
            setFilters={setFilters}
            onReset={() => setFilters(EMPTY)}
          />
        </div>

        <div className="flex flex-col gap-4">
          {isLoading ? (
            Array.from({ length: 6 }).map((_, i) => (
              <Card key={i} className="flex flex-col gap-3">
                <Skeleton className="h-5 w-2/3" />
                <Skeleton className="h-4 w-1/3" />
                <Skeleton className="h-4 w-1/2" />
              </Card>
            ))
          ) : isError ? (
            <ErrorState
              message="We couldn't load jobs."
              onRetry={() => refetch()}
            />
          ) : jobs.length === 0 ? (
            hasActiveFilters ? (
              <EmptyState
                icon={Briefcase}
                title="No jobs match these filters"
                description="Try widening or clearing your filters."
                action={
                  <Button size="sm" onClick={() => setFilters(EMPTY)}>
                    Reset filters
                  </Button>
                }
              />
            ) : (
              <EmptyState
                icon={Briefcase}
                title="We're fetching fresh jobs"
                description="Check back in a few minutes — new gigs are aggregated regularly."
                action={
                  <Button size="sm" onClick={() => refetch()}>
                    Refresh
                  </Button>
                }
              />
            )
          ) : (
            <>
              {jobs.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  onScore={handleScore}
                  scoring={scoringId === job.id && scoreJob.isPending}
                />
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
            </>
          )}
        </div>
      </div>
    </div>
  );
}
