"use client";

import React from "react";
import Link from "next/link";
import { resolveDocsLink, useOnDocsHost } from "./docsUrls";

interface DocsLinkProps {
  href: string;
  className?: string;
  children: React.ReactNode;
}

/**
 * A link written in the documentation: other pages open in place, on the subdomain or under
 * /docs; repository files and other sites open in a new tab.
 */
export const DocsLink: React.FC<DocsLinkProps> = ({ href, className, children }) => {
  const onDocsHost = useOnDocsHost();
  const target = resolveDocsLink(onDocsHost, href);
  if (target.external) {
    return (
      <a href={target.href} className={className} target="_blank" rel="noreferrer">
        {children}
      </a>
    );
  }
  return (
    <Link href={target.href} className={className}>
      {children}
    </Link>
  );
};
