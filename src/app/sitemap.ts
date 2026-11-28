import type { MetadataRoute } from "next";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { notices } from "@/db/schema";
import { routing } from "@/i18n/routing";

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "https://loksewa.net";

const STATIC_PATHS = ["", "/quiz", "/notes", "/rank"];

// Same reasoning as the home page: this reads the DB directly, which gives
// Next's build-time renderer no signal that it needs to stay fresh. Without
// this, new notices would never appear in the sitemap short of a redeploy.
export const revalidate = 3600; // 1 hour

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const entries: MetadataRoute.Sitemap = [];

  for (const path of STATIC_PATHS) {
    entries.push({
      url: `${SITE_URL}/${routing.defaultLocale}${path}`,
      alternates: {
        languages: Object.fromEntries(
          routing.locales.map((l) => [l, `${SITE_URL}/${l}${path}`]),
        ),
      },
      changeFrequency: path === "" ? "hourly" : "daily",
      priority: path === "" ? 1 : 0.7,
    });
  }

  const publishedNotices = await db
    .select({
      slug: notices.slug,
      updatedAt: notices.updatedAt,
      publishedAt: notices.publishedAt,
    })
    .from(notices)
    .where(eq(notices.status, "published"));

  for (const notice of publishedNotices) {
    entries.push({
      url: `${SITE_URL}/${routing.defaultLocale}/notice/${notice.slug}`,
      lastModified: notice.updatedAt,
      alternates: {
        languages: Object.fromEntries(
          routing.locales.map((l) => [
            l,
            `${SITE_URL}/${l}/notice/${notice.slug}`,
          ]),
        ),
      },
      changeFrequency: "monthly",
      priority: 0.5,
    });
  }

  return entries;
}
