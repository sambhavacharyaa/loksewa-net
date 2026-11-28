"use server";

import { auth } from "@/auth";
import { submitAttempt, type AnswerInput } from "@/db/quiz";

export async function submitQuizAttempt(
  attemptId: string,
  answers: AnswerInput[],
) {
  const session = await auth();
  if (!session?.user?.id) {
    throw new Error("Not signed in");
  }
  return submitAttempt(session.user.id, attemptId, answers);
}
