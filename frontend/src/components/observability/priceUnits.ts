/**
 * Token units accepted by the price form. Prices are always stored per million tokens;
 * the unit only changes how the user enters them, matching the provider's price sheet.
 */

export type PriceUnit = "1K" | "1M";

export const PRICE_UNITS: { id: PriceUnit; label: string; tokens: number }[] = [
  { id: "1M", label: "per 1M tokens", tokens: 1_000_000 },
  { id: "1K", label: "per 1K tokens", tokens: 1_000 },
];

/**
 * Converts a price entered in the selected unit into the stored per-million price.
 *
 * @param value - Price for one unit of tokens.
 * @param unit - Unit the price was entered in.
 * @returns Price per million tokens, rounded to 6 decimals to absorb float noise.
 */
export function toPerMillion(value: number, unit: PriceUnit): number {
  const tokens = PRICE_UNITS.find((u) => u.id === unit)?.tokens ?? 1_000_000;
  return Math.round(value * (1_000_000 / tokens) * 1e6) / 1e6;
}

/**
 * Formats a per-million price for the conversion preview.
 *
 * @param value - Price per million tokens.
 */
export function formatPerMillion(value: number): string {
  return `$${value.toLocaleString("en-US", { maximumFractionDigits: 6 })}`;
}
