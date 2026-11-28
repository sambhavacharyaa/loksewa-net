import { and, eq, isNotNull, sql } from "drizzle-orm";
import { db } from "./index";
import { attempts } from "./schema";

/**
 * Consecutive days (ending today or yesterday — a streak isn't broken
 * until a full day has passed with no finished attempt) with at least one
 * finished attempt. Computed on the fly rather than stored on `users`:
 * one query, no extra state that can drift out of sync with `attempts`.
 */
export async function getCurrentStreak(userId: string): Promise<number> {
  const rows = await db
    .select({ day: sql<string>`date(${attempts.finishedAt})` })
    .from(attempts)
    .where(and(eq(attempts.userId, userId), isNotNull(attempts.finishedAt)))
    .groupBy(sql`date(${attempts.finishedAt})`)
    .orderBy(sql`date(${attempts.finishedAt}) desc`);

  if (rows.length === 0) return 0;

  const days = rows.map((r) => new Date(r.day + "T00:00:00Z").getTime());
  const oneDayMs = 24 * 60 * 60 * 1000;
  const todayUtc = new Date();
  todayUtc.setUTCHours(0, 0, 0, 0);
  const today = todayUtc.getTime();

  // Most recent finished day must be today or yesterday, or the streak is
  // already broken.
  if (days[0] !== today && days[0] !== today - oneDayMs) return 0;

  let streak = 1;
  for (let i = 1; i < days.length; i++) {
    if (days[i - 1] - days[i] === oneDayMs) {
      streak++;
    } else {
      break;
    }
  }
  return streak;
}
