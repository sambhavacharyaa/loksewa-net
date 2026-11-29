import { getTranslations } from "next-intl/server";
import { signIn } from "@/auth";

export default async function SignInPage() {
  const t = await getTranslations("you");

  return (
    <div className="mx-auto flex max-w-sm flex-col gap-4 py-8">
      <h1 className="text-lg font-semibold">{t("signIn")}</h1>

      <form
        action={async () => {
          "use server";
          await signIn("google");
        }}
      >
        <button
          type="submit"
          className="w-full rounded-md border border-border bg-surface px-4 py-2.5 text-sm font-medium hover:bg-surface-2"
        >
          {t("continueWithGoogle")}
        </button>
      </form>

      <div className="flex items-center gap-2 text-xs text-muted">
        <div className="h-px flex-1 bg-border" />
        {t("or")}
        <div className="h-px flex-1 bg-border" />
      </div>

      <form
        action={async (formData) => {
          "use server";
          await signIn("nodemailer", { email: formData.get("email") });
        }}
        className="flex flex-col gap-2"
      >
        <input
          name="email"
          type="email"
          required
          placeholder={t("emailPlaceholder")}
          className="w-full rounded-md border border-border bg-surface px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-primary"
        />
        <button
          type="submit"
          className="w-full rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground"
        >
          {t("sendMeALink")}
        </button>
      </form>
    </div>
  );
}
