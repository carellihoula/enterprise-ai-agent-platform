/**
 * Splits a SKILL.md pasted into the instructions editor: its frontmatter fills the name and
 * description fields, and only the instructions stay in the editor.
 */

import { useEffect, useRef, useState } from "react";
import { useParseSkillText } from "@/hooks/useSkills";
import type { ParsedSkillText } from "@/lib/skillsApi";

// [Detection] A frontmatter is a block between two "---" lines at the very top of the text
const FRONTMATTER = /^﻿?---[ \t]*\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/;
const DEBOUNCE_MS = 400;

interface FrontmatterSplit {
  /** Message shown after a successful split. */
  notice: string | null;
  /** Why the pasted frontmatter could not be read, if it could not. */
  problem: string | null;
  isReading: boolean;
}

/**
 * Watches the instructions text and, when it starts with a frontmatter, reads it with the
 * server's strict parser and hands the three fields back. The split is applied only if the
 * text has not changed during the request, so typing is never overwritten.
 *
 * Args:
 *   instructions: Current instructions text.
 *   onSplit: Receives name, description and the instructions without the frontmatter.
 *   enabled: Turns detection off (read-only skills).
 */
export function useFrontmatterSplit(
  instructions: string,
  onSplit: (parsed: ParsedSkillText) => void,
  enabled = true,
): FrontmatterSplit {
  const parse = useParseSkillText();
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const latest = useRef(instructions);
  const onSplitRef = useRef(onSplit);
  const { mutate } = parse;

  useEffect(() => {
    latest.current = instructions;
    onSplitRef.current = onSplit;
  });

  useEffect(() => {
    if (!enabled || !FRONTMATTER.test(instructions)) return;
    const timer = window.setTimeout(() => {
      const sent = instructions;
      mutate(sent, {
        onSuccess: (parsed) => {
          // [Stale] The user kept typing during the request; the next change will retry
          if (latest.current !== sent) return;
          onSplitRef.current(parsed);
          setProblem(null);
          setNotice("Name and description were taken from the pasted frontmatter.");
        },
        onError: (err) => {
          if (latest.current === sent) setProblem(err.message);
        },
      });
    }, DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [instructions, enabled, mutate]);

  // [Derived] An old reason disappears as soon as the frontmatter is removed from the text
  const hasFrontmatter = enabled && FRONTMATTER.test(instructions);
  return { notice, problem: hasFrontmatter ? problem : null, isReading: parse.isPending };
}
