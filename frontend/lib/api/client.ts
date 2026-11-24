// API client: attaches the in-memory access token, performs a single silent
// refresh on 401, and surfaces a typed ApiError otherwise (02_AppFlow §2-3).
//
// Requests go to NEXT_PUBLIC_API_BASE (default "/api"), which Next rewrites to
// the backend so the httpOnly refresh cookie stays same-origin.

import {
  getAccessToken,
  setAccessToken,
  triggerExpire,
} from "./token-store";
import type { TokenResponse } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "/api";

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/** Pull a human message out of FastAPI's {detail: ...} envelope. */
function extractMessage(status: number, body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d.length > 0) {
      // 422 validation errors: [{loc, msg, ...}]
      const first = d[0] as { msg?: string };
      if (first?.msg) return first.msg;
    }
    if (d && typeof d === "object") return JSON.stringify(d);
  }
  return `Request failed (${status})`;
}

async function parseBody(res: Response): Promise<unknown> {
  if (res.status === 204) return null;
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  /** Skip the silent-refresh retry (used by the refresh/login calls). */
  skipAuthRetry?: boolean;
  /** Skip attaching the Authorization header (auth endpoints). */
  noAuth?: boolean;
  signal?: AbortSignal;
}

// Coalesce concurrent refreshes into one in-flight promise.
let refreshing: Promise<boolean> | null = null;

async function doRefresh(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          credentials: "include",
        });
        if (!res.ok) return false;
        const data = (await res.json()) as TokenResponse;
        setAccessToken(data.access_token);
        return true;
      } catch {
        return false;
      } finally {
        // allow subsequent refreshes
        setTimeout(() => {
          refreshing = null;
        }, 0);
      }
    })();
  }
  return refreshing;
}

async function rawFetch(path: string, opts: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (!opts.noAuth) {
    const token = getAccessToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }
  return fetch(`${API_BASE}${path}`, {
    method: opts.method ?? "GET",
    headers,
    credentials: "include",
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
  });
}

export async function apiFetch<T>(
  path: string,
  opts: RequestOptions = {},
): Promise<T> {
  let res = await rawFetch(path, opts);

  if (res.status === 401 && !opts.skipAuthRetry && !opts.noAuth) {
    const ok = await doRefresh();
    if (ok) {
      res = await rawFetch(path, opts);
    } else {
      triggerExpire();
      throw new ApiError(401, "Your session expired. Please log in again.");
    }
  }

  const body = await parseBody(res);
  if (!res.ok) {
    throw new ApiError(res.status, extractMessage(res.status, body), body);
  }
  return body as T;
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) =>
    apiFetch<T>(path, { method: "GET", signal }),
  post: <T>(path: string, body?: unknown, opts: RequestOptions = {}) =>
    apiFetch<T>(path, { ...opts, method: "POST", body }),
  patch: <T>(path: string, body?: unknown) =>
    apiFetch<T>(path, { method: "PATCH", body }),
  del: <T>(path: string) => apiFetch<T>(path, { method: "DELETE" }),
};
