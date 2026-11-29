import re
import unicodedata

# Carries over a real bug found and fixed in the original Next.js build
# (PLAN.md §12): \p{L}\p{N} alone covers Devanagari *consonants* but not
# dependent vowel signs (matras) — those are Unicode category Mn
# (nonspacing mark), not L. Stripping them turned "नेपालको संविधान" into
# "न-प-लक-स-व-ध-न", every vowel silently gone. Python's `re` module (unlike
# JS) has no native \p{...} Unicode property syntax, so this reimplements
# the same rule — keep letters, numbers, and marks — via `unicodedata`
# category codes, which is the Python-equivalent trap to avoid re-making.
_KEEP_CATEGORIES = {
    "Lu", "Ll", "Lt", "Lm", "Lo",  # letters
    "Nd", "Nl", "No",  # numbers
    "Mn", "Mc", "Me",  # marks — the category the original bug dropped
}


def slugify(value: str) -> str:
    value = value.strip().lower()
    out_chars = []
    for ch in value:
        if unicodedata.category(ch) in _KEEP_CATEGORIES:
            out_chars.append(ch)
        else:
            out_chars.append("-")
    slug = "".join(out_chars)
    slug = re.sub(r"-+", "-", slug)
    return slug.strip("-")
