/**
 * Unicode-aware slugify. \p{L}\p{N} alone covers Devanagari *consonants*
 * but not dependent vowel signs (matras, e.g. the ि in सिजन) — those are
 * Unicode category Mn (nonspacing mark), not L, so a first version of
 * this function stripped every matra as if it were a space. "नेपालको
 * संविधान" came out as "न-प-लक-स-व-ध-न" — the vowels silently gone,
 * every Nepali slug in the system unreadable. \p{M} (all three mark
 * categories) has to be preserved alongside \p{L}\p{N} for this to work
 * for any script that uses combining marks, not just Latin's accents.
 */
export function slugify(input: string): string {
  return input
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\p{M}]+/gu, "-")
    .replace(/^-+|-+$/g, "");
}
