/**
 * UI text for the public catalogue (browse, search, detail, access and the reader).
 *
 * The text lives in `src/locales/catalogue/<language>.json`, so translators can review it
 * as a spreadsheet: `npm run translations:export` writes a CSV and
 * `npm run translations:import -- <file.csv>` loads the corrections back. `translate` in
 * `i18n.ts` reads these after the main dictionary.
 */

import am from "@/locales/catalogue/am.json"
import en from "@/locales/catalogue/en.json"
import om from "@/locales/catalogue/om.json"
import type { LanguageCode } from "@/lib/i18n"

export const catalogueStrings: Record<LanguageCode, Record<string, string>> = { en, om, am }
