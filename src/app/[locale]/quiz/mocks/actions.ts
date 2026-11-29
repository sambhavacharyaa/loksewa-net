"use server";

import { eq, and } from "drizzle-orm";
import { auth } from "@/auth";
import { db } from "@/db";
import { attempts } from "@/db/schema";
import { getMockTestPercentile, getSectionBreakdown } from "@/db/mocktest";

export async function getMockTestSummary(attemptId: string, mockTestId: string, score: number) {
  const session = await auth();
  if (!session?.user?.id) throw new Error("Not signed in");

  // The section breakdown is this user's own performance — verify the
  // attempt is actually theirs before returning it, same as submitAttempt
  // already does for the attempt itself.
  const [owned] = await db
    .select({ id: attempts.id })
    .from(attempts)
    .where(and(eq(attempts.id, attemptId), eq(attempts.userId, session.user.id)));
  if (!owned) throw new Error("Attempt not found");

  const [percentile, sections] = await Promise.all([
    getMockTestPercentile(mockTestId, score),
    getSectionBreakdown(attemptId),
  ]);
  return { percentile, sections };
}
