/**
 * Unicode-aware slugify. Works for Devanagari as well as Latin text —
 * \p{L}\p{N} covers both scripts, so a Nepali title produces a real
 * Devanagari slug rather than stripping down to nothing.
 */
export function slugify(input: string): string {
  return input
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "");
}
