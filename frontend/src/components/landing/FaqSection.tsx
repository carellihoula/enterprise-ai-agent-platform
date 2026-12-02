import React from "react";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { LandingSection } from "./LandingPrimitives";
import { FAQS } from "./landingContent";

/**
 * Frequently asked questions in a single-open accordion.
 */
export const FaqSection: React.FC = () => (
  <LandingSection id="faq" label="FAQ" title="Questions people ask before they start.">
    <Accordion type="single" collapsible className="border-t border-(--lp-border)">
      {FAQS.map((faq) => (
        <AccordionItem key={faq.question} value={faq.question} className="border-(--lp-border)">
          <AccordionTrigger className="text-[16px] text-(--lp-fg) hover:text-(--lp-muted)">
            {faq.question}
          </AccordionTrigger>
          <AccordionContent className="max-w-3xl text-[15px] text-(--lp-muted)">
            {faq.answer}
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  </LandingSection>
);
