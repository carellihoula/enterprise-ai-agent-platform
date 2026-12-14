import React from "react";

interface DocSectionProps {
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  /** Bullet points; the section is hidden when empty. */
  items?: string[];
  children?: React.ReactNode;
}

/**
 * One titled section of a tool's detail page, as a bullet list or free content.
 */
export const DocSection: React.FC<DocSectionProps> = ({ title, icon: Icon, items, children }) => {
  if (!children && (!items || items.length === 0)) return null;
  return (
    <section className="space-y-2">
      <h3 className="flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
        <Icon className="h-4 w-4 text-zinc-400" /> {title}
      </h3>
      {children}
      {items && items.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-sm text-zinc-600">
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      )}
    </section>
  );
};
