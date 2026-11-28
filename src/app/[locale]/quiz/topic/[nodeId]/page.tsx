import { eq } from "drizzle-orm";
import { notFound, redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { db } from "@/db";
import { syllabusNodes } from "@/db/schema";
import { pickRandomQuestions, createAttempt, toPublicQuestion } from "@/db/quiz";
import { QuizRunner } from "@/components/quiz/quiz-runner";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

const QUESTIONS_PER_TOPIC_QUIZ = 10;

// Visiting this page creates an attempt row as a side effect (see below) —
// it must never be cached or statically generated.
export const dynamic = "force-dynamic";

export default async function TopicQuizPage({
  params,
}: {
  params: Promise<{ locale: Locale; nodeId: string }>;
}) {
  const { locale, nodeId } = await params;
  const session = await auth();
  if (!session?.user?.id) {
    redirect(`/${locale}/auth/sign-in`);
  }

  const t = await getTranslations("quiz");

  const [node] = await db
    .select()
    .from(syllabusNodes)
    .where(eq(syllabusNodes.id, nodeId));
  if (!node) notFound();

  const questions = await pickRandomQuestions(QUESTIONS_PER_TOPIC_QUIZ, nodeId);
  const title = locale === "en" ? node.titleEn : node.titleNe;

  if (questions.length === 0) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-lg font-semibold" lang={locale}>
          {title}
        </h1>
        <p className="text-sm text-muted">{t("noBankTopic")}</p>
        <Link href="/quiz" className="text-sm text-primary">
          ← {t("backToTopics")}
        </Link>
      </div>
    );
  }

  const attempt = await createAttempt(session.user.id, node.id, questions.length);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold" lang={locale}>
        {title}
      </h1>
      <QuizRunner attemptId={attempt.id} questions={questions.map(toPublicQuestion)} />
    </div>
  );
}
