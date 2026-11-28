import { and, eq, inArray, sql } from "drizzle-orm";
import { db } from "./index";
import {
  questions,
  attempts,
  attemptAnswers,
  topicMastery,
  type OptionKey,
} from "./schema";

/**
 * Picks up to `limit` random published questions, optionally scoped to one
 * syllabus node (topic practice) or across everything (the daily/mixed
 * quiz — PLAN.md §9 Phase 2). Postgres's `random()` ORDER BY is plenty fast
 * at this scale; revisit only if the bank gets into the hundreds of
 * thousands of rows.
 */
export async function pickRandomQuestions(limit: number, syllabusNodeId?: string) {
  return db
    .select()
    .from(questions)
    .where(
      syllabusNodeId
        ? and(eq(questions.status, "published"), eq(questions.syllabusNodeId, syllabusNodeId))
        : eq(questions.status, "published"),
    )
    .orderBy(sql`random()`)
    .limit(limit);
}

export async function createAttempt(
  userId: string,
  syllabusNodeId: string | null,
  totalQuestions: number,
) {
  const [attempt] = await db
    .insert(attempts)
    .values({ userId, syllabusNodeId, totalQuestions })
    .returning();
  return attempt;
}

/**
 * Strips the correct answer before a question ever reaches client-side
 * code — the quiz UI never receives it, so there's nothing to leak via
 * the browser's dev tools before the user has actually answered.
 */
export function toPublicQuestion(q: {
  id: string;
  stemNe: string;
  stemEn: string | null;
  options: { key: OptionKey; textNe: string; textEn?: string }[];
}) {
  return { id: q.id, stemNe: q.stemNe, stemEn: q.stemEn, options: q.options };
}

export type AnswerInput = { questionId: string; chosenOptionKey: OptionKey | null };

export type AttemptResult = {
  score: number;
  total: number;
  results: Array<{
    questionId: string;
    chosenOptionKey: OptionKey | null;
    correctOptionKey: OptionKey;
    isCorrect: boolean;
  }>;
};

/**
 * Scores an attempt and updates topic_mastery per question's own syllabus
 * node (not the attempt's — a daily/mixed quiz has no single node, but
 * each question still belongs to one, and mastery tracking should reflect
 * that regardless of which quiz mode surfaced the question).
 */
export async function submitAttempt(
  userId: string,
  attemptId: string,
  answers: AnswerInput[],
): Promise<AttemptResult> {
  const [attempt] = await db
    .select()
    .from(attempts)
    .where(and(eq(attempts.id, attemptId), eq(attempts.userId, userId)));
  if (!attempt) throw new Error("Attempt not found");
  if (attempt.finishedAt) throw new Error("Attempt already submitted");

  const questionIds = answers.map((a) => a.questionId);
  const rows = questionIds.length
    ? await db.select().from(questions).where(inArray(questions.id, questionIds))
    : [];
  const byId = new Map(rows.map((q) => [q.id, q]));

  const results: AttemptResult["results"] = [];
  let score = 0;

  for (const answer of answers) {
    const question = byId.get(answer.questionId);
    if (!question) continue; // stale/deleted question — skip rather than crash the attempt

    const isCorrect = answer.chosenOptionKey === question.correctOptionKey;
    if (isCorrect) score++;

    await db
      .insert(attemptAnswers)
      .values({
        attemptId,
        questionId: question.id,
        chosenOptionKey: answer.chosenOptionKey,
        isCorrect,
      })
      .onConflictDoNothing();

    await db
      .insert(topicMastery)
      .values({
        userId,
        syllabusNodeId: question.syllabusNodeId,
        correct: isCorrect ? 1 : 0,
        total: 1,
      })
      .onConflictDoUpdate({
        target: [topicMastery.userId, topicMastery.syllabusNodeId],
        set: {
          correct: sql`${topicMastery.correct} + ${isCorrect ? 1 : 0}`,
          total: sql`${topicMastery.total} + 1`,
          lastSeenAt: new Date(),
        },
      });

    results.push({
      questionId: question.id,
      chosenOptionKey: answer.chosenOptionKey,
      correctOptionKey: question.correctOptionKey,
      isCorrect,
    });
  }

  await db
    .update(attempts)
    .set({ finishedAt: new Date(), score, totalQuestions: results.length })
    .where(eq(attempts.id, attemptId));

  return { score, total: results.length, results };
}
