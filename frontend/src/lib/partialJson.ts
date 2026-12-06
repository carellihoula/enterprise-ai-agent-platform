/**
 * Reads the arguments of a tool call while the model is still writing them.
 */

/**
 * Parses a JSON object that may be cut anywhere, closing what is still open.
 *
 * @param text - JSON text written so far, e.g. `{"tasks": [{"title": "Sea`.
 * @returns The object it describes so far, or an empty object when nothing is readable yet.
 */
export function parsePartialJson(text: string): Record<string, unknown> {
  const source = text.trim();
  if (!source) return {};
  try {
    const parsed = JSON.parse(source);
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {};
  } catch {
    // [Partial Input] Close the open string, then the open arrays and objects, in order
  }
  const closers: string[] = [];
  let inString = false;
  let escaped = false;
  for (const char of source) {
    if (inString) {
      if (escaped) escaped = false;
      else if (char === "\\") escaped = true;
      else if (char === '"') inString = false;
      continue;
    }
    if (char === '"') inString = true;
    else if (char === "{") closers.push("}");
    else if (char === "[") closers.push("]");
    else if (char === "}" || char === "]") closers.pop();
  }
  let repaired = source + (inString ? '"' : "");
  // [Dangling Syntax] A trailing comma, colon or key without value cannot be closed as is
  repaired = repaired.replace(/,\s*$/, "").replace(/,?\s*"[^"]*"\s*:\s*$/, "");
  if (closers[closers.length - 1] === "}") {
    // [Unfinished Key] Inside an object, a last string without a colon is a key, not a value
    repaired = repaired.replace(/([{,])\s*"[^"]*"$/, "$1").replace(/,$/, "");
  }
  try {
    const parsed = JSON.parse(repaired + closers.reverse().join(""));
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}
