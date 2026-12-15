import { Card, Cards } from "fumadocs-ui/components/card";
import { DocsBody, DocsDescription, DocsPage, DocsTitle } from "fumadocs-ui/layouts/docs/page";
import { DocsLink } from "@/components/docs";
import { readNavigation, readPage, sentence } from "@/lib/docs/content";

/**
 * Home of the documentation: the introduction of docs/README.md, then every section as cards.
 *
 * Returns:
 *     JSX.Element: The documentation home.
 */
export default async function DocsHomePage() {
  const [sections, page] = await Promise.all([readNavigation(), readPage("index")]);
  // [Intro Only] The index's own link lists become the cards below
  const intro = (page?.markdown ?? "").split(/^## /m)[0].trim();

  return (
    <DocsPage tableOfContent={{ enabled: false }} footer={{ enabled: false }}>
      <DocsTitle>Enterprise AI Agent Platform</DocsTitle>
      <DocsDescription>{intro}</DocsDescription>
      <DocsBody>
        {sections.map((section) => (
          <section key={section.title}>
            <h2>{section.title}</h2>
            <Cards>
              {section.items.map((item) => (
                <DocsLink key={item.slug} href={`${item.slug}.md`} className="not-prose block">
                  <Card title={item.title} description={sentence(item.summary)} />
                </DocsLink>
              ))}
            </Cards>
          </section>
        ))}
      </DocsBody>
    </DocsPage>
  );
}
