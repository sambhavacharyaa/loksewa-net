import { defineRouting } from "next-intl/routing";

/**
 * Nepali is the default locale and the source of truth for exam content
 * (PLAN.md §12). Both locales are always indexed — this is the one SEO
 * decision that cannot be retrofitted cheaply, so it is in from commit 1.
 */
export const routing = defineRouting({
  locales: ["ne", "en"],
  defaultLocale: "ne",
  localePrefix: "always",
});

export type Locale = (typeof routing.locales)[number];
