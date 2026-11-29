import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { listMockTests } from "@/db/mocktest";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

export const dynamic = "force-dynamic";

export default async function MockTestsPage({
  params,
}: {
  params: Promise<{ locale: Locale }>;
}) {
  const { locale } = await params;
  const t = await getTranslations("quiz");
  const session = await auth();
  const tests = await listMockTests();

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("mockTests")}</h1>

      {tests.length === 0 ? (
        <p className="text-sm text-muted">{t("noMocks")}</p>
      ) : (
        <div className="flex flex-col gap-3">
          {tests.map((test) => {
            const title = locale === "en" ? test.titleEn : test.titleNe;
            return (
              <div
                key={test.id}
                className="rounded-xl border border-border bg-surface p-4"
              >
                <p className="font-medium" lang={locale}>
                  {title}
                </p>
                <p className="mt-1 text-xs text-muted">
                  {test.examTitleNe} · {test.durationMinutes} {t("minutes")} ·{" "}
                  {test.questionCount} {t("questionsCount")} · {test.attemptCount}{" "}
                  {t("takenBy")}
                </p>
                <Link
                  href={session?.user ? `/quiz/mocks/${test.id}` : "/auth/sign-in"}
                  className="mt-3 inline-flex items-center rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground"
                >
                  {t("startMock")}
                </Link>
              </div>
            );
          })}
        </div>
      )}

      <Link href="/quiz" className="text-sm text-primary">
        ← {t("backToTopics")}
      </Link>
    </div>
  );
}
