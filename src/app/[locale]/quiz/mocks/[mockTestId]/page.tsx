import { notFound, redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { getMockTest, getMockTestQuestions, startMockTestAttempt } from "@/db/mocktest";
import { toPublicQuestion } from "@/db/quiz";
import { QuizRunner } from "@/components/quiz/quiz-runner";
import type { Locale } from "@/i18n/routing";

// Visiting this page creates a timed attempt as a side effect — never
// cached or statically generated, same reasoning as the topic/daily
// quiz pages.
export const dynamic = "force-dynamic";

export default async function MockTestPage({
  params,
}: {
  params: Promise<{ locale: Locale; mockTestId: string }>;
}) {
  const { locale, mockTestId } = await params;
  const session = await auth();
  if (!session?.user?.id) {
    redirect(`/${locale}/auth/sign-in`);
  }

  const t = await getTranslations("quiz");

  const test = await getMockTest(mockTestId);
  if (!test) notFound();

  const questions = await getMockTestQuestions(mockTestId);
  const title = locale === "en" ? test.titleEn : test.titleNe;

  if (questions.length === 0) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-lg font-semibold" lang={locale}>
          {title}
        </h1>
        <p className="text-sm text-muted">{t("noMocks")}</p>
      </div>
    );
  }

  const attempt = await startMockTestAttempt(session.user.id, mockTestId, questions.length);
  const deadline = new Date(
    attempt.startedAt.getTime() + test.durationMinutes * 60_000,
  ).toISOString();

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold" lang={locale}>
        {title}
      </h1>
      <QuizRunner
        attemptId={attempt.id}
        questions={questions.map(toPublicQuestion)}
        deadline={deadline}
        mockTestId={mockTestId}
      />
    </div>
  );
}
