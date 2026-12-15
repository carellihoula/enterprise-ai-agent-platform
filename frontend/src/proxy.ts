import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/**
 * Serves the documentation on its own subdomain: a request to `docs.<domain>/<page>` is
 * rewritten to the `/docs/<page>` route, so `docs.example.com/agents` shows the agents page.
 * On the main domain, `/docs` keeps working, for instances without a docs subdomain.
 *
 * Args:
 *     request (NextRequest): The incoming request.
 *
 * Returns:
 *     NextResponse: A rewrite to the docs route on the docs subdomain, otherwise the request
 *         as is.
 */
export function proxy(request: NextRequest) {
  const host = (request.headers.get("x-forwarded-host") ?? request.headers.get("host") ?? "").toLowerCase();
  if (!host.startsWith("docs.")) return NextResponse.next();
  const { pathname } = request.nextUrl;
  // [Idempotent] An old /docs/... link on the subdomain still lands on the right page
  if (pathname === "/docs" || pathname.startsWith("/docs/")) return NextResponse.next();
  const url = request.nextUrl.clone();
  url.pathname = pathname === "/" ? "/docs" : `/docs${pathname}`;
  return NextResponse.rewrite(url);
}

export const config = {
  // [Assets] Framework files, the API and files with an extension are served as they are
  matcher: ["/((?!_next/|api/|.*\\.[a-zA-Z0-9]+$).*)"],
};
