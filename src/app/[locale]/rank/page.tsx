import { getTranslations } from "next-intl/server";

export default async function RankPage() {
  const t = await getTranslations("rank");
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("title")}</h1>
      <div className="flex gap-2 text-sm">
        <span className="rounded-full bg-surface-2 px-3 py-1 font-medium">
          {t("week")}
        </span>
        <span className="rounded-full px-3 py-1 text-muted">{t("month")}</span>
        <span className="rounded-full px-3 py-1 text-muted">
          {t("allTime")}
        </span>
      </div>
      <p className="text-sm text-muted">{t("loginToSeeRank")}</p>
    </div>
  );
}
