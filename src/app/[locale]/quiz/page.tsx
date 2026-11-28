import { getTranslations } from "next-intl/server";

export default async function QuizPage() {
  const t = await getTranslations("quiz");
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("title")}</h1>
      <p className="text-sm text-muted">{t("noBank")}</p>
    </div>
  );
}
