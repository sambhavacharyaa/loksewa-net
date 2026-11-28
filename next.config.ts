import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

const nextConfig: NextConfig = {
  // Standalone output for the Docker image on VPS A (Dockerfile copies
  // .next/standalone rather than shipping node_modules).
  output: "standalone",
  // cacheComponents (Next 16's explicit-cache model) is left off for now:
  // this app is DB-backed and auth-gated end to end, so most routes are
  // genuinely dynamic. Revisit once specific routes are known to benefit
  // from "use cache" (e.g. the exam-hub and topic pages in PLAN.md §8).
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default withNextIntl(nextConfig);
