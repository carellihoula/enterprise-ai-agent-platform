/**
 * Editorial accent typeface of the landing page: a serif italic used for single words in
 * headlines. Body text uses Geist and labels use Geist Mono, both loaded by the root layout.
 */

import { Instrument_Serif } from "next/font/google";

export const landingSerif = Instrument_Serif({
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
  variable: "--font-lp-serif",
  display: "swap",
});
