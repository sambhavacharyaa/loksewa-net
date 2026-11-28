import { getTranslations } from "next-intl/server";
import { desc, eq, sql } from "drizzle-orm";
import { Megaphone, Flame, ArrowRight, MessageSquare, ArrowBigUp } from "lucide-react";
import { auth } from "@/auth";
import { db } from "@/db";
import { notices, questions } from "@/db/schema";
import { getCurrentStreak } from "@/db/streak";
import { listPosts } from "@/db/community";
import { Link } from "@/i18n/navigation";
import { PushSubscribeButton } from "@/components/push-subscribe";
import type { Locale } from "@/i18n/routing";

// This reads the notices table directly (not via fetch()), which gives
// Next's static-vs-dynamic heuristic no signal to go on — without this it
// silently prerendered the feed once at build time and never updated.
// The whole point of this page is live official notices, so force it.
export const dynamic = "force-dynamic";

export default async function HomePage({
  params,
}: {
  params: Promise<{ locale: Locale }>;
}) {
  const { locale } = await params;
  const t = await getTranslations("home");
  const tCommunity = await getTranslations("community");
  const session = await auth();

  // Never auto-publish scraped government data (PLAN.md §2 decision 7) —
  // this only ever reads rows an admin has already approved.
  const publishedNotices = await db
    .select()
    .from(notices)
    .where(eq(notices.status, "published"))
    .orderBy(desc(notices.publishedAt))
    .limit(5);

  const [{ hasQuestions }] = await db
    .select({ hasQuestions: sql<boolean>`count(*) > 0` })
    .from(questions)
    .where(eq(questions.status, "published"));

  const streak = session?.user?.id ? await getCurrentStreak(session.user.id) : 0;
  const recentPosts = await listPosts(10);

  return (
    <div className="flex flex-col gap-4">
      <section
        aria-labelledby="official-notices-heading"
        className="rounded-xl border border-border bg-surface"
      >
        <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <Megaphone className="h-4 w-4 text-official" />
            <h2
              id="official-notices-heading"
              className="text-sm font-semibold"
            >
              {t("officialNotices")}
            </h2>
          </div>
          <PushSubscribeButton />
        </div>

        {publishedNotices.length === 0 ? (
          <div className="flex flex-col items-start gap-2 px-4 py-6 text-sm text-muted">
            <p>{t("emptyNotices")}</p>
          </div>
        ) : (
          <ul className="divide-y divide-border">
            {publishedNotices.map((notice) => {
              // English translation can lag the Nepali original (PLAN.md
              // §10 risk) — fall back rather than show an empty line.
              const title =
                locale === "en" && notice.titleEn ? notice.titleEn : notice.titleNe;
              return (
                <li key={notice.id}>
                  <Link
                    href={`/notice/${notice.slug}`}
                    className="block px-4 py-3 hover:bg-surface-2"
                  >
                    <p
                      className="text-sm font-medium"
                      lang={locale === "en" && notice.titleEn ? "en" : "ne"}
                    >
                      {title}
                    </p>
                    {notice.publishedAt && (
                      <p className="mt-1 text-xs text-muted">
                        {notice.publishedAt.toISOString().slice(0, 10)}
                      </p>
                    )}
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-border bg-surface p-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">{t("dailyQuiz")}</h2>
          <span className="inline-flex items-center gap-1 rounded-full bg-surface-2 px-2 py-0.5 text-xs font-medium text-muted">
            <Flame className="h-3.5 w-3.5" />
            {streak}
          </span>
        </div>
        {!hasQuestions ? (
          <p className="mt-2 text-sm text-muted">{t("comingSoon")}</p>
        ) : (
          <Link
            href={session?.user ? "/quiz/daily" : "/auth/sign-in"}
            className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground"
          >
            {t("startQuiz")}
            <ArrowRight className="h-4 w-4" />
          </Link>
        )}
      </section>

      <section className="rounded-xl border border-border bg-surface">
        <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold">{tCommunity("title")}</h2>
          <Link href="/p/new" className="text-xs font-medium text-primary">
            + {tCommunity("newPost")}
          </Link>
        </div>

        {recentPosts.length === 0 ? (
          <p className="px-4 py-6 text-sm text-muted">{tCommunity("empty")}</p>
        ) : (
          <ul className="divide-y divide-border">
            {recentPosts.map((post) => (
              <li key={post.id}>
                <Link href={`/p/${post.slug}`} className="block px-4 py-3 hover:bg-surface-2">
                  <p className="text-sm font-medium" lang="ne">
                    {post.title}
                  </p>
                  <div className="mt-1 flex items-center gap-3 text-xs text-muted">
                    <span>{post.authorName}</span>
                    <span className="inline-flex items-center gap-0.5">
                      <ArrowBigUp className="h-3 w-3" />
                      {post.score}
                    </span>
                    <span className="inline-flex items-center gap-0.5">
                      <MessageSquare className="h-3 w-3" />
                      {post.commentCount}
                    </span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
