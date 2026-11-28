import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { db } from "@/db";
import { exams } from "@/db/schema";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { NewPostForm } from "./new-post-form";

export default async function NewPostPage({
  params,
}: {
  params: Promise<{ locale: Locale }>;
}) {
  const { locale } = await params;
  const session = await auth();
  if (!session?.user) {
    redirect(`/${locale}/auth/sign-in`);
  }

  const t = await getTranslations("community");
  const examList = await db.select().from(exams);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("newPost")}</h1>
      <NewPostForm exams={examList} locale={locale} />
      <Link href="/" className="text-sm text-primary">
        ← {t("backToCommunity")}
      </Link>
    </div>
  );
}
