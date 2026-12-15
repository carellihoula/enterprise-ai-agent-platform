import React from "react";
import { Markdown } from "fumadocs-core/content/md";
import { rehypeCode, remarkGfm, remarkHeading } from "fumadocs-core/mdx-plugins";
import defaultMdxComponents from "fumadocs-ui/mdx";
import { DocsLink } from "./DocsLink";

interface DocsContentProps {
  markdown: string;
}

const COMPONENTS = {
  ...defaultMdxComponents,
  // [Links] Links between .md files open the matching page on the current host
  a: ({ href, children }: React.ComponentProps<"a">) => <DocsLink href={href ?? "#"}>{children}</DocsLink>,
};

/**
 * A page's Markdown, rendered with the Fumadocs typography: heading anchors (matching the
 * table of contents), GitHub tables, and code highlighted in light and dark themes.
 */
export const DocsContent: React.FC<DocsContentProps> = ({ markdown }) => (
  <Markdown remarkPlugins={[remarkGfm, remarkHeading]} rehypePlugins={[rehypeCode]} components={COMPONENTS}>
    {markdown}
  </Markdown>
);
