"use client";

import React, { useMemo } from "react";
import { BookOpen } from "lucide-react";
import type * as PageTree from "fumadocs-core/page-tree";
import { DocsLayout } from "fumadocs-ui/layouts/docs";
import { RootProvider } from "fumadocs-ui/provider/next";
import { REPOSITORY_WEB_URL, useAppHref, useOnDocsHost } from "./docsUrls";

interface DocsShellProps {
  tree: PageTree.Root;
  children: React.ReactNode;
}

/**
 * Rewrites the tree's `/docs/...` addresses for the docs subdomain, where pages live at the
 * root (`docs.example.com/agents`).
 *
 * Args:
 *     node (PageTree.Node): A node of the sidebar tree.
 *
 * Returns:
 *     PageTree.Node: The node with subdomain addresses.
 */
function toDocsHost<T extends PageTree.Node>(node: T): T {
  if (node.type === "page") return { ...node, url: node.url.replace(/^\/docs/, "") || "/" };
  if (node.type === "folder") return { ...node, children: node.children.map(toDocsHost) };
  return node;
}

/**
 * Frame of the documentation, built on Fumadocs: sidebar by section, search (Ctrl/Cmd+K),
 * theme switch, and links to the app and the repository.
 */
export const DocsShell: React.FC<DocsShellProps> = ({ tree, children }) => {
  const onDocsHost = useOnDocsHost();
  const appHref = useAppHref();
  const hostTree = useMemo(
    () => (onDocsHost ? { ...tree, children: tree.children.map(toDocsHost) } : tree),
    [onDocsHost, tree],
  );

  return (
    // [Search] The index is a static file built with the pages, so search works offline too
    <RootProvider search={{ options: { type: "static", api: "/docs/search" } }}>
      <DocsLayout
        // [Tree Memo] Fumadocs keeps the first tree it gets; remount once the host is known
        key={onDocsHost ? "docs-host" : "main-host"}
        tree={hostTree}
        githubUrl={REPOSITORY_WEB_URL}
        nav={{
          url: onDocsHost ? "/" : "/docs",
          title: (
            <span className="flex items-center gap-2 font-semibold">
              <span className="flex h-6 w-6 items-center justify-center rounded-md bg-fd-primary text-fd-primary-foreground">
                <BookOpen className="h-3.5 w-3.5" />
              </span>
              Agent Platform
              <span className="font-normal text-fd-muted-foreground">Docs</span>
            </span>
          ),
        }}
        links={[{ text: "Open the app", url: appHref, external: true }]}
      >
        {children}
      </DocsLayout>
    </RootProvider>
  );
};
