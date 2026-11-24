import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/**
 * Route protection (02_AppFlow §1). The access token lives in memory (not
 * readable here), so middleware gates on the presence of the httpOnly refresh
 * cookie as the session signal:
 *   - unauthenticated → protected route  ⇒ redirect to /login?next=<path>
 *   - authenticated    → /login or /signup ⇒ redirect to /app
 * Final auth validity is still enforced by the API (401 → silent refresh → expire).
 */

const REFRESH_COOKIE = "refresh_token";
const PUBLIC_AUTH_ROUTES = ["/login", "/signup"];

function isProtected(pathname: string): boolean {
  return pathname === "/onboarding" || pathname.startsWith("/app");
}

export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  const hasSession = Boolean(req.cookies.get(REFRESH_COOKIE)?.value);

  if (isProtected(pathname) && !hasSession) {
    const url = req.nextUrl.clone();
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }

  if (hasSession && PUBLIC_AUTH_ROUTES.includes(pathname)) {
    const url = req.nextUrl.clone();
    url.pathname = "/app";
    url.search = "";
    return NextResponse.redirect(url);
  }

  return NextResponse.next();
}

export const config = {
  // Exclude API proxy, Next internals, and static assets.
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
};
