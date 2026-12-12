export type ApplicationStatus =
  | "saved" | "research_completed" | "draft_prepared" | "applied_manually"
  | "response_received" | "interview_scheduled" | "rejected"
  | "offer_received" | "withdrawn";

export interface ApplicationRecord {
  id: string;
  user_id: string;
  job_id: string;
  status: ApplicationStatus;
  created_at: string;
  updated_at: string;
}

export interface ApplicationDetails {
  note: string | null;
  applied_at: string | null;
  interview_at: string | null;
  reminder_at: string | null;
}

export interface OutreachDraft {
  id: string;
  draft_type: string;
  status: string;
  job_id: string | null;
  subject: string | null;
  body: string;
  recipient: string | null;
  revision: number;
  updated_at: string;
}

export interface DraftVersion {
  draft: OutreachDraft;
  archived: boolean;
}

export interface FollowUp {
  available: boolean;
  reason: string;
  earliest_at: string | null;
}

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(`Request failed with status ${status}`);
  }
}

export function isSecureService(url: URL) {
  return !url.username && !url.password && (
    url.protocol === "https:" ||
    (url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))
  );
}

export class HiringClient {
  constructor(
    private readonly baseUrl: string,
    private readonly token: () => Promise<string> | string,
    private readonly timeoutMs = 10000,
  ) {}

  protected async send(
    path: string, method = "GET", body?: object, key?: string,
  ): Promise<Response> {
    const base = new URL(this.baseUrl);
    const target = new URL(path, base);
    if (!isSecureService(base) || target.origin !== base.origin || !target.pathname.startsWith("/v1/")) {
      throw new ApiError(400);
    }
    const headers = new Headers({ Authorization: `Bearer ${await this.token()}` });
    if (body) headers.set("Content-Type", "application/json");
    if (key) headers.set("Idempotency-Key", key);
    const response = await fetch(target, {
      method,
      headers,
      body: body && JSON.stringify(body),
      signal: AbortSignal.timeout(this.timeoutMs),
      redirect: "error",
      cache: "no-store",
    });
    if (!response.ok) throw new ApiError(response.status);
    return response;
  }

  protected async request<T>(path: string, method = "GET", body?: object, key?: string): Promise<T> {
    const response = await this.send(path, method, body, key);
    if (response.status === 204) return undefined as T;
    return await response.json() as T;
  }

  applications(offset = 0, limit = 50) {
    return this.request<ApplicationRecord[]>(`/v1/applications?offset=${offset}&limit=${limit}`);
  }

  saveApplication(jobId: string) {
    return this.request<ApplicationRecord>(`/v1/applications/jobs/${encodeURIComponent(jobId)}`, "POST");
  }

  setStatus(id: string, previous: ApplicationStatus, status: ApplicationStatus, occurredAt?: string) {
    return this.request<ApplicationRecord>(`/v1/applications/${encodeURIComponent(id)}/status`, "POST", {
      previous_status: previous, status, occurred_at: occurredAt,
    });
  }

  setDetails(id: string, details: ApplicationDetails) {
    return this.request<ApplicationDetails>(`/v1/applications/${encodeURIComponent(id)}/details`, "PUT", details);
  }

  followUpReady(id: string) {
    return this.request<FollowUp>(`/v1/applications/${encodeURIComponent(id)}/follow-up`);
  }

  followUp(id: string, profileId: string, key: string) {
    const path = `/v1/applications/${encodeURIComponent(id)}/follow-up/${encodeURIComponent(profileId)}`;
    return this.request<OutreachDraft>(path, "POST", undefined, key);
  }

  drafts(offset = 0, limit = 50) {
    return this.request<DraftVersion[]>(`/v1/drafts?offset=${offset}&limit=${limit}`);
  }

  editDraft(id: string, expectedRevision: number, subject: string | null, body: string) {
    return this.request<DraftVersion>(`/v1/drafts/${encodeURIComponent(id)}`, "PUT", {
      expected_revision: expectedRevision, subject, body,
    });
  }
}
