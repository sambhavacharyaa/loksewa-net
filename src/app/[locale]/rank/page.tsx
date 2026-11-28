import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { getLeaderboard, type LeaderboardPeriod } from "@/db/community";
import { Link } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

// Reads contributions directly — same reasoning as every other DB-backed
// page in this app: no signal for Next's static heuristic, so force it.
export const dynamic = "force-dynamic";

const PERIODS: LeaderboardPeriod[] = ["week", "month", "all"];
const PERIOD_LABEL_KEY: Record<LeaderboardPeriod, "week" | "month" | "allTime"> = {
  week: "week",
  month: "month",
  all: "allTime",
};

export default async function RankPage({
  searchParams,
}: {
  searchParams: Promise<{ period?: string }>;
}) {
  const t = await getTranslations("rank");
  const session = await auth();
  const { period: periodParam } = await searchParams;
  const period: LeaderboardPeriod = PERIODS.includes(periodParam as LeaderboardPeriod)
    ? (periodParam as LeaderboardPeriod)
    : "week";

  const leaders = await getLeaderboard(period, 20);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t("title")}</h1>
      <div className="flex gap-2 text-sm">
        {PERIODS.map((p) => (
          <Link
            key={p}
            href={{ pathname: "/rank", query: { period: p } }}
            className={cn(
              "rounded-full px-3 py-1 font-medium",
              p === period ? "bg-surface-2" : "text-muted",
            )}
          >
            {t(PERIOD_LABEL_KEY[p])}
          </Link>
        ))}
      </div>

      {!session?.user && (
        <p className="text-sm text-muted">{t("loginToSeeRank")}</p>
      )}

      {leaders.length === 0 ? (
        <p className="text-sm text-muted">—</p>
      ) : (
        <ol className="flex flex-col divide-y divide-border rounded-xl border border-border bg-surface">
          {leaders.map((leader, i) => (
            <li
              key={leader.userId}
              className={cn(
                "flex items-center justify-between gap-2 px-4 py-2.5 text-sm",
                session?.user?.id === leader.userId && "bg-good-soft",
              )}
            >
              <span className="flex items-center gap-3">
                <span className="w-5 text-right text-xs font-medium text-muted tabular-nums">
                  {i + 1}
                </span>
                <span className="font-medium">{leader.name ?? leader.email}</span>
              </span>
              <span className="font-semibold tabular-nums">{leader.points}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
