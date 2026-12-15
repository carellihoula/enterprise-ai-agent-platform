"use client";

import { useSyncExternalStore } from "react";

// [Source Links] Files outside the documentation (deploy scripts, the license) open on GitHub
export const REPOSITORY_WEB_URL = "https://github.com/carellihoula/enterprise-ai-agent-platform";
const EXTERNAL = /^[a-z][a-z0-9+.-]*:/i;

const noSubscription = () => () => {};

/**
 * Tells whether the page is served from the documentation subdomain (`docs.<domain>`).
 *
 * Returns:
 *     bool: True on the subdomain, false on the main domain and during server rendering.
 */
export function useOnDocsHost(): boolean {
  // [Hydration] The server renders the /docs links; the browser switches them after hydration
  return useSyncExternalStore(
    noSubscription,
    () => window.location.hostname.startsWith("docs."),
    () => false,
  );
}

/**
 * Builds the address of a documentation page for the current host.
 *
 * Args:
 *     onDocsHost (bool): Whether the page is served from the docs subdomain.
 *     slug (str): The page slug; `index` is the home of the documentation.
 *     hash (str, optional): An anchor inside the page, with its leading `#`.
 *
 * Returns:
 *     str: `/agents` on the subdomain, `/docs/agents` on the main domain.
 */
export function docsHref(onDocsHost: boolean, slug: string, hash = ""): string {
  const base = onDocsHost ? "" : "/docs";
  const page = slug === "index" ? base || "/" : `${base}/${slug}`;
  return `${page}${hash}`;
}

/**
 * Resolves a link written in a Markdown file of docs/ to where it should open.
 *
 * Args:
 *     onDocsHost (bool): Whether the page is served from the docs subdomain.
 *     href (str): The link as written, such as `models.md#local-models` or `../LICENSE`.
 *
 * Returns:
 *     dict: `href` to open, and `external` when it leaves the documentation.
 */
export function resolveDocsLink(onDocsHost: boolean, href: string): { href: string; external: boolean } {
  if (EXTERNAL.test(href)) return { href, external: true };
  if (href.startsWith("#")) return { href, external: false };
  const [target, anchor = ""] = href.split("#");
  const hash = anchor ? `#${anchor}` : "";
  if (/^[\w-]+\.md$/i.test(target)) {
    const slug = target.replace(/\.md$/i, "").toLowerCase();
    return { href: docsHref(onDocsHost, slug === "readme" ? "index" : slug, hash), external: false };
  }
  // [Repository Files] Paths are relative to docs/, so ../deploy becomes deploy on GitHub
  const repoPath = new URL(target, "https://repo.invalid/docs/").pathname.replace(/^\//, "");
  return { href: `${REPOSITORY_WEB_URL}/blob/master/${repoPath}${hash}`, external: true };
}

/**
 * Address of the application itself, seen from the documentation.
 *
 * Returns:
 *     str: The main domain on the docs subdomain, otherwise the root of the current site.
 */
export function useAppHref(): string {
  return useSyncExternalStore(
    noSubscription,
    () => {
      const { protocol, hostname, port } = window.location;
      if (!hostname.startsWith("docs.")) return "/";
      return `${protocol}//${hostname.slice(5)}${port ? `:${port}` : ""}/`;
    },
    () => "/",
  );
}
