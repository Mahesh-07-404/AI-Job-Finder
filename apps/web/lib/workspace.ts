import { z } from "zod";
import { ApiError, HiringClient } from "./hiring-client";

export const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
export const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
export const publishableKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "";
export const localOperator = process.env.NEXT_PUBLIC_OPERATOR_MODE === "true";
export const identifier = z.string().uuid();
export const requestKey = () => crypto.randomUUID();
export const label = (value: string) => value.replaceAll("_", " ").replace(/^./, (first) => first.toUpperCase());
export const initial = (value: string) => value.split(/\s+/).slice(0, 2).map((word) => word.charAt(0)).join("").toUpperCase();
export function date(value: string) {
  const parsed = new Date(value);
  return Number.isFinite(parsed.valueOf()) ? new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" }).format(parsed) : "Date unavailable";
}

export function usableUrl(value: string) {
  try {
    const url = new URL(value);
    return /^https?:$/.test(url.protocol) && !url.username && !url.password;
  } catch {
    return false;
  }
}

export function errorText(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401) return "Your session has expired or the credentials were declined.";
    if (error.status === 404) return "This record or capability is unavailable for your account.";
    if (error.status === 409) return "This record changed or is still processing. Refresh and try again.";
    if (error.status === 422) return "Check the submitted information and try again.";
  }
  return "The workspace could not complete the request. Check your connection and try again.";
}

export interface Capabilities {
  mode: "operator" | "authenticated";
  job_analysis: boolean;
  contact_reports: boolean;
  candidate_profiles: boolean;
  matching: boolean;
  discovery: boolean;
  drafts: boolean;
  applications: boolean;
  notifications: boolean;
  worker_enabled: boolean;
  private_storage: boolean;
  local_model: boolean;
  search_enabled: boolean;
  verification_enabled: boolean;
  budget: { max_requests: number; max_sources: number; max_tokens: number; max_duration_seconds: number; max_estimated_cost: string | null };
}

export interface Progress {
  percent: number;
  pending: number;
  failed: number;
  active_steps: string[];
  message: string;
}

export interface Job {
  id: string;
  title: string;
  company_name?: string | null;
  company_id?: string | null;
  canonical_url?: string | null;
  status?: string;
  description?: string | null;
}

export interface Citation {
  id: string;
  claim: { statement: string };
  source: { url: string | null; source_type: string; retrieved_at: string };
  locator?: string | null;
  status: string;
}

export interface ContactReport {
  id: string;
  status: string;
  job: Job | null;
  company: { id: string; official_name: string } | null;
  recruitment_routes: { id: string; route_type: string; email: string | null; url: string | null; job_id: string | null; evidence: { record_id: string }[] }[];
  verification: { route_id: string; provenance: { status: string }; ownership: { status: string }; freshness: { status: string }; relevance: { status: string }; deliverability: { status: string } }[];
  official_application_fallback: string | null;
  limitations: { code: string; description: string }[];
}

export type Run = { run_id: string };
export type Profile = { profile: { id: string; preferred_name: string | null; skills: { name: string }[]; preferences?: { titles: string[] } }; consent: true; in_app_notifications: boolean; scheduled_discovery: boolean };
export type Notice = { job_id: string; created_at: string; read_at: string | null };

export class WorkspaceClient extends HiringClient {
  me() { return this.request<{ user_id: string }>("/v1/me"); }
  settings() { return this.request<Capabilities>("/v1/settings/capabilities"); }
  analyze(input: { url?: string; description?: string }) {
    return this.request<Run>("/v1/jobs/analyze", "POST", input, requestKey());
  }
  analysis(id: string) { return this.request<{ job: Job | null; limitations: string[] }>(`/v1/jobs/analysis/${identifier.parse(id)}/result`); }
  jobs() { return this.request<Job[]>("/v1/jobs?limit=30"); }
  report(id: string) { return this.request<ContactReport>(`/v1/reports/${identifier.parse(id)}`); }
  graph(id: string) { return this.request<{ nodes: { id: string; label: string; kind: string }[]; edges: { source: string; target: string; relation: string; state: string }[] }>(`/v1/jobs/${identifier.parse(id)}/hiring-graph?depth=2`); }
  evidence(id: string) { return this.request<Citation[]>(`/v1/reports/${identifier.parse(id)}/evidence`); }
  contactRun(job: string) { return this.request<Run>(`/v1/jobs/${identifier.parse(job)}/contact-intelligence`, "POST", undefined, requestKey()); }
  researchProgress(kind: "analysis" | "contact" | "career", id: string) {
    const path = { analysis: "/v1/jobs/analysis", contact: "/v1/contact-intelligence", career: "/v1/career/runs" }[kind];
    return this.request<Progress>(`${path}/${identifier.parse(id)}`);
  }
  cancel(id: string) { return this.request(`/v1/jobs/analysis/${identifier.parse(id)}/cancel`, "POST"); }
  profile(id: string) { return this.request<Profile>(`/v1/career/profiles/${identifier.parse(id)}`); }
  saveProfile(profile: Profile) { return this.request<Profile>(`/v1/career/profiles/${identifier.parse(profile.profile.id)}`, "PUT", profile); }
  removeProfile(id: string) { return this.request<void>(`/v1/career/profiles/${identifier.parse(id)}`, "DELETE"); }
  career(profile: string, kind: "matches" | "drafts" | "discovery", id: string) {
    return this.request<Run>(`/v1/career/profiles/${identifier.parse(profile)}/${kind}/${identifier.parse(id)}`, "POST", undefined, requestKey());
  }
  artifact(id: string) { return this.request<{ kind: string; result: Record<string, unknown> }>(`/v1/career/artifacts/${identifier.parse(id)}`); }
  sources() { return this.request<Record<string, string>>("/v1/settings/sources"); }
  notices(profile: string) { return this.request<Notice[]>(`/v1/career/profiles/${identifier.parse(profile)}/notifications`); }
  markRead(profile: string, job: string) { return this.request<void>(`/v1/career/profiles/${identifier.parse(profile)}/notifications/${identifier.parse(job)}/read`, "POST"); }
  exportDraft(id: string) { return this.send(`/v1/drafts/${identifier.parse(id)}/export`).then((response) => response.blob()); }
  archive(id: string, revision: number, archived: boolean) {
    return this.request(`/v1/drafts/${identifier.parse(id)}/archive?expected_revision=${revision}&archived=${archived}`, "POST");
  }
}
