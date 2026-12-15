import type * as PageTree from "fumadocs-core/page-tree";
import type { DocsNavSection } from "./content";

/**
 * Builds the Fumadocs sidebar tree from the sections of docs/README.md: one separator per
 * section, then its pages, under the `/docs` base path.
 *
 * Args:
 *     sections (DocsNavSection[]): The sections read from the index.
 *
 * Returns:
 *     PageTree.Root: The tree given to the docs layout.
 */
export function buildPageTree(sections: DocsNavSection[]): PageTree.Root {
  const children: PageTree.Node[] = [{ type: "page", name: "Introduction", url: "/docs" }];
  for (const section of sections) {
    children.push({ type: "separator", name: section.title });
    for (const item of section.items) {
      children.push({ type: "page", name: item.title, url: `/docs/${item.slug}` });
    }
  }
  return { name: "Documentation", children };
}
