import { eq, sql } from "drizzle-orm";
import { getTranslations } from "next-intl/server";
import { Flame, ArrowRight, Timer } from "lucide-react";
import { auth } from "@/auth";
import { db } from "@/db";
import { exams, syllabusNodes, questions } from "@/db/schema";
import { getCurrentStreak } from "@/db/streak";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

// Reads the DB directly (question counts, streak) — same reasoning as the
// home page fix in Phase 1: without this it would silently freeze at
// build-time counts.
export const dynamic = "force-dynamic";

export default async function QuizListPage({
  params,
}: {
  params: Promise<{ locale: Locale }>;
}) {
  const { locale } = await params;
  const t = await getTranslations("quiz");
  const session = await auth();

  const [{ totalPublished }] = await db
    .select({ totalPublished: sql<number>`count(*)` })
    .from(questions)
    .where(eq(questions.status, "published"));

  const nodes = await db
    .select({
      id: syllabusNodes.id,
      titleNe: syllabusNodes.titleNe,
      titleEn: syllabusNodes.titleEn,
      examTitleNe: exams.titleNe,
      examTitleEn: exams.titleEn,
      count: sql<number>`count(${questions.id})`,
    })
    .from(syllabusNodes)
    .innerJoin(exams, eq(syllabusNodes.examId, exams.id))
    .leftJoin(
      questions,
      sql`${questions.syllabusNodeId} = ${syllabusNodes.id} and ${questions.status} = 'published'`,
    )
    .groupBy(syllabusNodes.id, syllabusNodes.titleNe, syllabusNodes.titleEn, exams.titleNe, exams.titleEn)
    .having(sql`count(${questions.id}) > 0`);

  const streak = session?.user?.id ? await getCurrentStreak(session.user.id) : 0;

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("title")}</h1>

      <section className="rounded-xl border border-border bg-surface p-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">{t("dailyQuiz")}</h2>
          <span className="inline-flex items-center gap-1 rounded-full bg-surface-2 px-2 py-0.5 text-xs font-medium text-muted">
            <Flame className="h-3.5 w-3.5" />
            {streak}
          </span>
        </div>

        {Number(totalPublished) === 0 ? (
          <p className="mt-2 text-sm text-muted">{t("noBank")}</p>
        ) : session?.user ? (
          <Link
            href="/quiz/daily"
            className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground"
          >
            {t("startDaily")}
            <ArrowRight className="h-4 w-4" />
          </Link>
        ) : (
          <Link href="/auth/sign-in" className="mt-2 block text-sm text-primary">
            {t("signInToTrack")}
          </Link>
        )}
      </section>

      <Link
        href="/quiz/mocks"
        className="flex items-center justify-between gap-2 rounded-xl border border-border bg-surface p-4 hover:bg-surface-2"
      >
        <span className="flex items-center gap-2 text-sm font-semibold">
          <Timer className="h-4 w-4" />
          {t("mockTests")}
        </span>
        <ArrowRight className="h-4 w-4 text-muted" />
      </Link>

      {nodes.length > 0 && (
        <section className="rounded-xl border border-border bg-surface">
          <div className="border-b border-border px-4 py-3">
            <h2 className="text-sm font-semibold">{t("questions")}</h2>
          </div>
          <ul className="divide-y divide-border">
            {nodes.map((node) => {
              const title = locale === "en" ? node.titleEn : node.titleNe;
              const examTitle = locale === "en" ? node.examTitleEn : node.examTitleNe;
              return (
                <li key={node.id}>
                  <Link
                    href={session?.user ? `/quiz/topic/${node.id}` : "/auth/sign-in"}
                    className="flex items-center justify-between gap-2 px-4 py-3 hover:bg-surface-2"
                  >
                    <span className="min-w-0">
                      <span className="block text-sm font-medium" lang={locale}>
                        {title}
                      </span>
                      <span className="block text-xs text-muted">{examTitle}</span>
                    </span>
                    <span className="shrink-0 text-xs text-muted">
                      {node.count} {t("questions")}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
