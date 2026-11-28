const DEVANAGARI = /[ऀ-ॿ]/;

/**
 * Heuristic for legacy Preeti-font Nepali: the text is plausibly meant to
 * be Devanagari but contains only ASCII — a strong sign it's Preeti-encoded
 * glyphs rather than real Unicode. Preeti text needs a dedicated converter;
 * we don't guess the conversion here, we just flag it loudly so it never
 * silently becomes mojibake in the DB. Shared by the Excel importer
 * (PLAN.md §7) and the admin bulk-paste question entry.
 */
export function looksLikePreeti(value: string): boolean {
  const trimmed = value.trim();
  if (trimmed.length === 0) return false;
  if (DEVANAGARI.test(trimmed)) return false;
  // Plain English prose is also ASCII-only — only flag strings that are NOT
  // readable English (no vowels in normal distribution, or odd symbol runs
  // typical of Preeti, e.g. clusters of { } | ^ ).
  const hasPreetiSymbols = /[{}|^]/.test(trimmed);
  const looksEnglish = /^[A-Za-z0-9\s.,!?'"()%-]+$/.test(trimmed);
  return hasPreetiSymbols || !looksEnglish;
}
