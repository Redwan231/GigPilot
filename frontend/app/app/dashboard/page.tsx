"use client";

import {
  PieChart,
  Pie,
  Cell,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { BarChart3 } from "lucide-react";
import { Card, Skeleton, EmptyState, ErrorState } from "@/components/ui";
import { useStats, useCredits } from "@/lib/api/hooks";

// Palette from 03_UI_Spec §6 — Won=success, Lost=danger, No-response=warn, else ink-400.
const OUTCOME_COLORS: Record<string, string> = {
  won: "var(--success)",
  lost: "var(--danger)",
  no_response: "var(--warn)",
  pending: "var(--ink-400)",
};
const OUTCOME_LABELS: Record<string, string> = {
  won: "Won",
  lost: "Lost",
  no_response: "No response",
  pending: "Pending",
};

const tooltipStyle = {
  backgroundColor: "var(--surface)",
  border: "1px solid var(--border)",
  borderRadius: "10px",
  color: "var(--text)",
  fontSize: "12px",
};

function StatTile({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <Card>
      <p className="text-caption text-text-muted">{label}</p>
      <p className="mt-1 text-h1 text-text">{value}</p>
      {sub && <p className="mt-1 text-small text-text-muted">{sub}</p>}
    </Card>
  );
}

export default function DashboardPage() {
  const { data: stats, isLoading, isError, refetch } = useStats();
  const { data: credits } = useCredits();

  if (isLoading) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-8 w-48" />
        <div className="grid gap-4 sm:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-28 w-full" />
          ))}
        </div>
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }
  if (isError || !stats) {
    return <ErrorState message="We couldn't load your stats." onRetry={() => refetch()} />;
  }

  const pieData = Object.entries(stats.by_outcome)
    .filter(([k]) => k !== "pending")
    .map(([k, v]) => ({ key: k, name: OUTCOME_LABELS[k] ?? k, value: v }))
    .filter((d) => d.value > 0);

  const scoreData = [
    { name: "Won", value: stats.avg_won_score ?? 0, color: "var(--success)" },
    { name: "Lost", value: stats.avg_lost_score ?? 0, color: "var(--danger)" },
  ];
  const hasScoreData =
    stats.avg_won_score !== null || stats.avg_lost_score !== null;

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-h1 text-text">Dashboard</h1>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile
          label="Win rate"
          value={`${Math.round(stats.win_rate * 100)}%`}
          sub={`${stats.outcome_marked} marked`}
        />
        <StatTile label="Total proposals" value={String(stats.total_proposals)} />
        <StatTile
          label="Won"
          value={String(stats.by_outcome.won ?? 0)}
          sub={`${stats.by_outcome.lost ?? 0} lost`}
        />
        <StatTile
          label="Drafts used this month"
          value={
            credits ? `${credits.drafts_used}/${credits.drafts_quota}` : "—"
          }
          sub={credits?.period_end ? `Resets ${credits.period_end}` : undefined}
        />
      </div>

      {/* Proposals sent over time (line) */}
      {stats.sent_over_time.length > 0 && (
        <Card>
          <h2 className="mb-4 text-h3 text-text">Proposals sent over time</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={stats.sent_over_time}>
                <CartesianGrid
                  vertical={false}
                  stroke="var(--border)"
                  strokeOpacity={0.4}
                />
                <XAxis
                  dataKey="date"
                  tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                  axisLine={{ stroke: "var(--border)" }}
                  tickLine={false}
                />
                <YAxis
                  allowDecimals={false}
                  tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip contentStyle={tooltipStyle} />
                <Line
                  type="monotone"
                  dataKey="count"
                  name="Proposals"
                  stroke="var(--accent)"
                  strokeWidth={2}
                  dot={{ r: 3, fill: "var(--accent)" }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {stats.outcome_marked === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No outcomes marked yet"
          description="Mark proposal outcomes to unlock your win-rate insights."
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {/* Outcome breakdown (pie) */}
          <Card>
            <h2 className="mb-4 text-h3 text-text">Outcome breakdown</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={55}
                    outerRadius={85}
                    paddingAngle={2}
                  >
                    {pieData.map((d) => (
                      <Cell key={d.key} fill={OUTCOME_COLORS[d.key] ?? "var(--ink-400)"} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend
                    formatter={(v) => (
                      <span style={{ color: "var(--text-muted)", fontSize: 12 }}>{v}</span>
                    )}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </Card>

          {/* Avg score won vs lost (bar) */}
          <Card>
            <h2 className="mb-4 text-h3 text-text">Avg match score: won vs lost</h2>
            {hasScoreData ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={scoreData}>
                    <CartesianGrid
                      vertical={false}
                      stroke="var(--border)"
                      strokeOpacity={0.4}
                    />
                    <XAxis
                      dataKey="name"
                      tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                      axisLine={{ stroke: "var(--border)" }}
                      tickLine={false}
                    />
                    <YAxis
                      domain={[0, 100]}
                      tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "var(--surface-2)" }} />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                      {scoreData.map((d) => (
                        <Cell key={d.name} fill={d.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-small text-text-muted">
                Scores appear once you have scored, won, and lost jobs.
              </p>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
