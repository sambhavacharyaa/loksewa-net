"use server";

import { auth } from "@/auth";
import { db } from "@/db";
import { reviewQueue } from "@/db/schema";
import { submitAttempt, type AnswerInput } from "@/db/quiz";
import type { Locale } from "@/i18n/routing";

export async function submitQuizAttempt(
  attemptId: string,
  answers: AnswerInput[],
  locale: Locale,
) {
  const session = await auth();
  if (!session?.user?.id) {
    throw new Error("Not signed in");
  }
  return submitAttempt(session.user.id, attemptId, answers, locale);
}

/**
 * The "report" affordance every AI-written block carries (PLAN.md §6c).
 * Lands in the same review_queue as scraped notices — one moderation
 * surface, not a separate one per content type.
 */
export async function reportExplanation(questionId: string, note?: string) {
  const session = await auth();
  if (!session?.user?.id) {
    throw new Error("Not signed in");
  }

  await db.insert(reviewQueue).values({
    kind: "explanation_report",
    payload: { questionId, reportedBy: session.user.id, note: note ?? null },
    status: "pending",
  });
}
