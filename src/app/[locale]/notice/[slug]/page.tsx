import { and, eq } from "drizzle-orm";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { Megaphone, FileText } from "lucide-react";
import { db } from "@/db";
import { notices } from "@/db/schema";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { decodeSlug } from "@/lib/decode-slug";

type Props = { params: Promise<{ locale: Locale; slug: string }> };

async function getNotice(slug: string) {
  const [notice] = await db
    .select()
    .from(notices)
    .where(and(eq(notices.slug, slug), eq(notices.status, "published")));
  return notice ?? null;
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug: rawSlug } = await params;
  const slug = decodeSlug(rawSlug);
  const notice = await getNotice(slug);
  if (!notice) return {};

  const title =
    locale === "en" && notice.titleEn ? notice.titleEn : notice.titleNe;
  const description =
    locale === "en"
      ? notice.summaryEn ?? notice.summaryNe ?? title
      : notice.summaryNe ?? title;

  return {
    title,
    description,
    alternates: {
      languages: { ne: `/ne/notice/${slug}`, en: `/en/notice/${slug}` },
    },
  };
}

export default async function NoticePage({ params }: Props) {
  const { locale, slug: rawSlug } = await params;
  const slug = decodeSlug(rawSlug);
  const notice = await getNotice(slug);
  const t = await getTranslations("notice");

  if (!notice) notFound();

  const hasEnglish = locale === "en" && !!notice.titleEn;
  const title = hasEnglish ? notice.titleEn! : notice.titleNe;
  const summary = hasEnglish
    ? notice.summaryEn ?? notice.summaryNe
    : notice.summaryNe;
  const bodyLang = hasEnglish ? "en" : "ne";

  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "NewsArticle",
    headline: notice.titleNe,
    datePublished: notice.publishedAt?.toISOString(),
    dateModified: notice.updatedAt.toISOString(),
    inLanguage: "ne",
    publisher: {
      "@type": "GovernmentOrganization",
      name: "Public Service Commission, Nepal",
      url: "https://psc.gov.np",
    },
    ...(notice.pdfUrl ? { url: notice.pdfUrl } : {}),
  };

  return (
    <article className="flex flex-col gap-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />

      <div className="flex items-center gap-2 text-xs font-medium text-official">
        <Megaphone className="h-3.5 w-3.5" />
        {t("official")}
      </div>

      <h1 className="text-lg font-semibold" lang={bodyLang}>
        {title}
      </h1>

      {notice.publishedAt && (
        <p className="text-xs text-muted">
          {notice.publishedAt.toISOString().slice(0, 10)} · {t("source")}
        </p>
      )}

      {summary && (
        <p className="text-sm leading-relaxed" lang={bodyLang}>
          {summary}
        </p>
      )}

      {notice.pdfUrl && (
        <a
          href={notice.pdfUrl}
          target="_blank"
          rel="noreferrer noopener"
          className="inline-flex items-center gap-1.5 self-start rounded-md border border-border bg-surface px-3 py-2 text-sm font-medium hover:bg-surface-2"
        >
          <FileText className="h-4 w-4" />
          {t("viewPdf")}
        </a>
      )}

      <Link href="/" className="mt-2 text-sm text-primary">
        ← {t("backToHome")}
      </Link>
    </article>
  );
}
