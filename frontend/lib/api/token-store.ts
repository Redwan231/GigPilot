// In-memory access token (never localStorage — 02_AppFlow §3). Module-scoped so
// both the API client and the auth context read/write the same value.

let accessToken: string | null = null;
let onExpire: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

/** Registered by the auth provider: called when a silent refresh fails. */
export function setOnExpire(cb: (() => void) | null): void {
  onExpire = cb;
}

export function triggerExpire(): void {
  accessToken = null;
  onExpire?.();
}
