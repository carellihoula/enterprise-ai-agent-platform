import type { Metadata } from "next";
import { DocsShell } from "@/components/docs";
import { readNavigation } from "@/lib/docs/content";
import { buildPageTree } from "@/lib/docs/tree";
import "./docs.css";

export const metadata: Metadata = {
  title: { default: "Documentation · Enterprise AI Agent Platform", template: "%s · Agent Platform Docs" },
  description: "Install, configure and use Enterprise AI Agent Platform, self-hosted or hosted.",
};

/**
 * Frame of every documentation page, with the sidebar built from docs/README.md.
 *
 * Args:
 *     children (React.ReactNode): The page.
 *
 * Returns:
 *     JSX.Element: The documentation layout.
 */
export default async function DocsLayout({ children }: LayoutProps<"/docs">) {
  const tree = buildPageTree(await readNavigation());
  return <DocsShell tree={tree}>{children}</DocsShell>;
}
