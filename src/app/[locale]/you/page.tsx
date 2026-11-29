import { getTranslations } from "next-intl/server";
import { Flame, Trophy } from "lucide-react";
import { auth, signOut } from "@/auth";
import { getCurrentStreak } from "@/db/streak";
import { getUserTotalPoints } from "@/db/community";
import { Link } from "@/i18n/navigation";

// Reads streak/points directly from the DB — same reasoning as every
// other signed-in page: no signal for Next's static heuristic.
export const dynamic = "force-dynamic";

export default async function YouPage() {
  const t = await getTranslations("you");
  const tQuiz = await getTranslations("quiz");
  const session = await auth();

  if (!session?.user?.id) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-lg font-semibold">{t("title")}</h1>
        <Link
          href="/auth/sign-in"
          className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
        >
          {t("signIn")}
        </Link>
      </div>
    );
  }

  const [streak, points] = await Promise.all([
    getCurrentStreak(session.user.id),
    getUserTotalPoints(session.user.id),
  ]);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("title")}</h1>

      <div className="rounded-xl border border-border bg-surface p-4 text-sm">
        <p className="font-medium">{session.user.name ?? session.user.email}</p>
        <p className="text-muted">{session.user.email}</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-xl border border-border bg-surface p-4 text-center">
          <div className="flex items-center justify-center gap-1.5 text-2xl font-semibold">
            <Flame className="h-5 w-5 text-official" />
            {streak}
          </div>
          <p className="mt-1 text-xs text-muted">{tQuiz("streak")}</p>
        </div>
        <div className="rounded-xl border border-border bg-surface p-4 text-center">
          <div className="flex items-center justify-center gap-1.5 text-2xl font-semibold">
            <Trophy className="h-5 w-5 text-primary" />
            {points}
          </div>
          <p className="mt-1 text-xs text-muted">{t("contributionPoints")}</p>
        </div>
      </div>

      <form
        action={async () => {
          "use server";
          await signOut();
        }}
      >
        <button
          type="submit"
          className="w-full rounded-md border border-border bg-surface px-4 py-2.5 text-sm font-medium text-official hover:bg-surface-2"
        >
          {t("signOut")}
        </button>
      </form>
    </div>
  );
}
