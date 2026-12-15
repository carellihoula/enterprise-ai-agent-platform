import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTableOfContents } from "fumadocs-core/content/toc";
import { DocsBody, DocsDescription, DocsPage, DocsTitle, EditOnGitHub } from "fumadocs-ui/layouts/docs/page";
import { DocsContent } from "@/components/docs";
import { REPOSITORY_WEB_URL } from "@/components/docs/docsUrls";
import { listSlugs, readPage } from "@/lib/docs/content";

// [Static] Every page is built once from docs/; an unknown slug is a 404, not a file lookup
export const dynamicParams = false;

/**
 * Lists the pages to build.
 *
 * Returns:
 *     list[dict]: One `{ slug }` per page of the documentation index.
 */
export async function generateStaticParams() {
  return (await listSlugs()).map((slug) => ({ slug }));
}

/**
 * Tab title and description of a page.
 *
 * Args:
 *     props (PageProps): The route parameters.
 *
 * Returns:
 *     Metadata: The page title and description.
 */
export async function generateMetadata({ params }: PageProps<"/docs/[slug]">): Promise<Metadata> {
  const page = await readPage((await params).slug);
  return { title: page?.title ?? "Not found", description: page?.description };
}

/**
 * One page of the documentation, with its table of contents on the side.
 *
 * Args:
 *     props (PageProps): The route parameters.
 *
 * Returns:
 *     JSX.Element: The page.
 *
 * Raises:
 *     notFound: When the slug is not a page of the index.
 */
export default async function DocsSlugPage({ params }: PageProps<"/docs/[slug]">) {
  const page = await readPage((await params).slug);
  if (!page) notFound();
  const file = page.slug === "architecture" ? "ARCHITECTURE.md" : `${page.slug}.md`;

  return (
    <DocsPage toc={getTableOfContents(page.markdown)}>
      <DocsTitle>{page.title}</DocsTitle>
      <DocsDescription>{page.description}</DocsDescription>
      <DocsBody>
        <DocsContent markdown={page.markdown} />
      </DocsBody>
      <EditOnGitHub href={`${REPOSITORY_WEB_URL}/blob/master/docs/${file}`} />
    </DocsPage>
  );
}
