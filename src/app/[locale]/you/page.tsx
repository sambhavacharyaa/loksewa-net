import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { Link } from "@/i18n/navigation";

export default async function YouPage() {
  const t = await getTranslations("you");
  const session = await auth();

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("title")}</h1>

      {session?.user ? (
        <div className="rounded-xl border border-border bg-surface p-4 text-sm">
          <p className="font-medium">{session.user.name ?? session.user.email}</p>
          <p className="text-muted">{session.user.email}</p>
        </div>
      ) : (
        <Link
          href="/auth/sign-in"
          className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
        >
          {t("signIn")}
        </Link>
      )}
    </div>
  );
}
