import { getTranslations } from "next-intl/server";

export default async function NotesPage() {
  const t = await getTranslations("notes");
  const home = await getTranslations("home");
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("title")}</h1>
      <p className="text-sm text-muted">{home("comingSoon")}</p>
    </div>
  );
}
