// API DTOs — mirror backend/app/schemas/*. Keep in sync with the backend contract.

export interface UserPublic {
  id: string;
  email: string;
  profile_complete: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserPublic;
}

export interface Profile {
  display_name: string;
  primary_category: string;
  skills: string[];
  experience_level: string;
  hourly_rate: string | null;
  bio: string | null;
  style_tone: string | null;
  style_length: string | null;
  style_greeting: string | null;
  profile_version: number;
}

export interface MeResponse {
  id: string;
  email: string;
  profile_complete: boolean;
  profile: Profile | null;
}

export interface ProfilePatch {
  display_name?: string;
  primary_category?: string;
  skills?: string[];
  experience_level?: string;
  hourly_rate?: number | null;
  bio?: string | null;
  style_tone?: string | null;
  style_length?: string | null;
  style_greeting?: string | null;
}

export interface CreditsResponse {
  tier: string;
  drafts_quota: number;
  drafts_used: number;
  drafts_remaining: number;
  period_end: string | null;
}

export interface StatsResponse {
  total_proposals: number;
  by_outcome: Record<string, number>;
  outcome_marked: number;
  win_rate: number;
  avg_won_score: number | null;
  avg_lost_score: number | null;
  sent_over_time: { date: string; count: number }[];
}

export interface Sample {
  id: string;
  source_type: "paste" | "upload";
  content: string;
  created_at: string;
}

export interface ScoreSummary {
  score: number;
  confidence: string;
  dimensions: Record<string, number>;
}

export interface ScoreDetail extends ScoreSummary {
  reasoning: string | null;
}

export interface JobListItem {
  id: string;
  platform: string;
  external_id: string;
  title: string;
  company: string | null;
  category: string | null;
  skills: string[];
  budget_min: string | null;
  budget_max: string | null;
  currency: string;
  url: string;
  posted_at: string | null;
  is_active: boolean;
  score: ScoreSummary | null;
}

export interface ProposalSummary {
  id: string;
  status: string;
  outcome: string;
  voice_matched: boolean;
  created_at: string;
}

export interface JobDetail extends JobListItem {
  description: string;
  score: ScoreDetail | null;
  proposals: ProposalSummary[];
}

export interface JobList {
  items: JobListItem[];
  next_cursor: string | null;
}

export interface ScoreResponse {
  score: number;
  confidence: string;
  dimensions: Record<string, number>;
  reasoning: string | null;
  profile_version: number;
  cached: boolean;
}

export interface ReasoningResponse {
  reasoning: string;
  cached: boolean;
}

export interface DraftResponse {
  draft: string;
  voice_matched: boolean;
  credits_remaining: number | null;
}

export type ProposalOutcome = "pending" | "won" | "lost" | "no_response";
export type ProposalStatus = "draft" | "used";

export interface Proposal {
  id: string;
  job_id: string;
  content: string;
  status: ProposalStatus | string;
  outcome: ProposalOutcome | string;
  voice_matched: boolean;
  created_at: string;
  updated_at: string;
  job_title: string | null;
  job_platform: string | null;
}

export interface ProposalList {
  items: Proposal[];
  next_cursor: string | null;
}

export interface JobFilters {
  platform?: string;
  category?: string;
  skill?: string;
  budget_min?: number;
  budget_max?: number;
  min_score?: number;
  sort?: "newest" | "score";
  limit?: number;
  cursor?: string;
}
