import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { pickRandomQuestions, createAttempt, toPublicQuestion } from "@/db/quiz";
import { QuizRunner } from "@/components/quiz/quiz-runner";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

const DAILY_QUIZ_SIZE = 10;

// Same reasoning as the topic quiz page — creates an attempt row on visit.
export const dynamic = "force-dynamic";

export default async function DailyQuizPage({
  params,
}: {
  params: Promise<{ locale: Locale }>;
}) {
  const { locale } = await params;
  const session = await auth();
  if (!session?.user?.id) {
    redirect(`/${locale}/auth/sign-in`);
  }

  const t = await getTranslations("quiz");
  const questions = await pickRandomQuestions(DAILY_QUIZ_SIZE);

  if (questions.length === 0) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-lg font-semibold">{t("dailyQuiz")}</h1>
        <p className="text-sm text-muted">{t("noBank")}</p>
        <Link href="/quiz" className="text-sm text-primary">
          ← {t("backToTopics")}
        </Link>
      </div>
    );
  }

  // No single syllabus node for a mixed quiz — each answer still updates
  // its own question's topic mastery (see src/db/quiz.ts).
  const attempt = await createAttempt(session.user.id, null, questions.length);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("dailyQuiz")}</h1>
      <QuizRunner attemptId={attempt.id} questions={questions.map(toPublicQuestion)} />
    </div>
  );
}
