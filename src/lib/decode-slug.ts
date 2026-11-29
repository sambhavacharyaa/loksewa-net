/**
 * Next.js App Router does NOT automatically decode a dynamic route
 * segment's percent-encoding — `params.slug` arrives as the literal
 * string "%E0%A4%96..." for a non-ASCII slug, not the real Devanagari
 * text. Confirmed by logging the actual param value, not assumed: every
 * Nepali-titled post or notice 404'd because the raw encoded string never
 * matched anything in the DB. English-titled content never exposed this
 * (ASCII has nothing to percent-encode), which is exactly why it stayed
 * hidden until a real Devanagari post existed to click through to.
 */
export function decodeSlug(raw: string): string {
  try {
    return decodeURIComponent(raw);
  } catch {
    // Malformed percent-encoding — fall back to the raw value rather than
    // throwing; the lookup will just find nothing and 404 normally.
    return raw;
  }
}
