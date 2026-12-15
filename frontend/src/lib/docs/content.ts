import { promises as fs } from "fs";
import path from "path";

/** One page of the documentation sidebar. */
export interface DocsNavItem {
  slug: string;
  title: string;
  summary: string;
}

/** A titled group of pages in the sidebar, taken from a `##` section of docs/README.md. */
export interface DocsNavSection {
  title: string;
  items: DocsNavItem[];
}

/** A page ready to render. */
export interface DocsPage {
  slug: string;
  title: string;
  /** One-line summary from docs/README.md, shown under the title. */
  description: string;
  /** Section of the sidebar the page belongs to. */
  section: string;
  markdown: string;
}

// [Build Only] The pages are pre-rendered, so the reads below are marked turbopackIgnore: the
// docs are not traced into the server bundle.
// [Single Source] The Markdown files of the repository's docs/ folder are the documentation;
// DOCS_DIR overrides it when the files live elsewhere (for example in a container image)
const DOCS_DIR = process.env.DOCS_DIR ?? path.join(process.cwd(), "..", "docs");
const INDEX_FILE = "README.md";
const LINK_ITEM = /^\s*-\s+\[([^\]]+)\]\(([^)#]+\.md)\)\s*:?\s*(.*)$/;

/**
 * Turns a Markdown file name into its page slug.
 *
 * Args:
 *     file (str): A file name such as `ARCHITECTURE.md`.
 *
 * Returns:
 *     str: The lowercase slug, such as `architecture`.
 */
export function slugOf(file: string): string {
  return path.basename(file, ".md").toLowerCase();
}

/**
 * Reads the sidebar from the "Start here", "Run the platform"... sections of docs/README.md, so
 * adding a page to that index is enough to publish it.
 *
 * Returns:
 *     DocsNavSection[]: The sections in the order of the index.
 */
export async function readNavigation(): Promise<DocsNavSection[]> {
  const index = await fs.readFile(/*turbopackIgnore: true*/ path.join(DOCS_DIR, INDEX_FILE), "utf8");
  const sections: DocsNavSection[] = [];
  let lastItem: DocsNavItem | null = null;
  for (const line of index.split("\n")) {
    if (line.startsWith("## ")) {
      sections.push({ title: line.slice(3).trim(), items: [] });
      lastItem = null;
      continue;
    }
    const match = LINK_ITEM.exec(line);
    if (match && sections.length > 0) {
      lastItem = { slug: slugOf(match[2]), title: match[1], summary: match[3].trim() };
      sections[sections.length - 1].items.push(lastItem);
    } else if (lastItem && /^\s{2,}\S/.test(line)) {
      // [Wrapped Lines] A summary continued on the next indented line
      lastItem.summary = `${lastItem.summary} ${line.trim()}`;
    }
  }
  return sections.filter((section) => section.items.length > 0);
}

/**
 * Reads one page of the documentation.
 *
 * Args:
 *     slug (str): The page slug; the index page has the slug `index`.
 *
 * Returns:
 *     DocsPage | null: The page, or null when no listed page has this slug.
 */
export async function readPage(slug: string): Promise<DocsPage | null> {
  let file = INDEX_FILE;
  let entry: { item: DocsNavItem; section: string } | null = null;
  if (slug !== "index") {
    for (const section of await readNavigation()) {
      const item = section.items.find((candidate) => candidate.slug === slug);
      if (item) entry = { item, section: section.title };
    }
    // [Allow List] Only pages of the index are served, never an arbitrary path
    if (!entry) return null;
    const files = await fs.readdir(/*turbopackIgnore: true*/ DOCS_DIR);
    const match = files.find((name) => name.endsWith(".md") && slugOf(name) === slug);
    if (!match) return null;
    file = match;
  }
  const markdown = await fs.readFile(path.join(/*turbopackIgnore: true*/ DOCS_DIR, file), "utf8");
  const heading = /^#\s+(.+)$/m.exec(markdown);
  return {
    slug,
    title: heading ? heading[1].trim() : slug,
    description: entry ? sentence(entry.item.summary) : "",
    section: entry?.section ?? "Documentation",
    // [Layout] The page header shows the title, so the Markdown's own first heading is dropped
    markdown: heading ? markdown.replace(heading[0], "").trimStart() : markdown,
  };
}

/**
 * Lists the slugs of every listed page, for static generation.
 *
 * Returns:
 *     str[]: The page slugs.
 */
export async function listSlugs(): Promise<string[]> {
  return (await readNavigation()).flatMap((section) => section.items.map((item) => item.slug));
}

/**
 * Every listed page, for the search index.
 *
 * Returns:
 *     DocsPage[]: The pages in the order of the sidebar.
 */
export async function readAllPages(): Promise<DocsPage[]> {
  const pages = await Promise.all((await listSlugs()).map((slug) => readPage(slug)));
  return pages.filter((page): page is DocsPage => page !== null);
}

/**
 * Turns an index summary ("install on your server...") into a sentence.
 *
 * Args:
 *     summary (str): The summary from docs/README.md.
 *
 * Returns:
 *     str: The summary with a capital letter and a final period, or "" when empty.
 */
export function sentence(summary: string): string {
  const text = summary.trim().replace(/\.$/, "");
  return text ? `${text.charAt(0).toUpperCase()}${text.slice(1)}.` : "";
}
