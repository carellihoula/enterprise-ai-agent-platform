import { remarkGfm, structure } from "fumadocs-core/mdx-plugins";
import { createSearchAPI } from "fumadocs-core/search/server";
import { readAllPages } from "@/lib/docs/content";

// [Static] Built once with the pages; the browser downloads the index and searches locally
export const dynamic = "force-static";

/**
 * Serves the search index of the documentation.
 *
 * Returns:
 *     Response: The exported index the search dialog loads.
 */
export async function GET() {
  const pages = await readAllPages();
  const search = createSearchAPI("advanced", {
    indexes: pages.map((page) => ({
      id: page.slug,
      title: page.title,
      description: page.description,
      breadcrumbs: [page.section],
      url: `/docs/${page.slug}`,
      // [Sections] Indexed per heading, so a result opens the matching section of the page
      structuredData: structure(page.markdown, [remarkGfm]),
    })),
  });
  return search.staticGET();
}
