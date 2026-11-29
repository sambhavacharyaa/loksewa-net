import { and, asc, desc, eq, inArray, isNotNull, sql } from "drizzle-orm";
import { db } from "./index";
import {
  mockTests,
  mockTestQuestions,
  questions,
  attempts,
  attemptAnswers,
  syllabusNodes,
} from "./schema";

export async function createMockTest(input: {
  examId: string;
  titleNe: string;
  titleEn: string;
  durationMinutes: number;
}) {
  const [test] = await db.insert(mockTests).values(input).returning();
  return test;
}

export async function addQuestionsToMockTest(mockTestId: string, questionIds: string[]) {
  if (questionIds.length === 0) return;
  // Append after whatever's already there rather than assuming this is the
  // first batch — admin tooling adds questions incrementally.
  const [{ maxOrder }] = await db
    .select({ maxOrder: sql<number>`coalesce(max(${mockTestQuestions.sortOrder}), -1)` })
    .from(mockTestQuestions)
    .where(eq(mockTestQuestions.mockTestId, mockTestId));

  await db
    .insert(mockTestQuestions)
    .values(
      questionIds.map((questionId, i) => ({
        mockTestId,
        questionId,
        sortOrder: maxOrder + 1 + i,
      })),
    )
    .onConflictDoNothing();
}

export async function listMockTests() {
  // The correlated-subquery column references below are written as plain
  // qualified strings ("mock_tests.id"), not interpolated Drizzle column
  // objects (${mockTests.id}). Confirmed the hard way: Drizzle decides
  // whether to qualify a column based on whether it's ambiguous within
  // the OUTER query's own FROM/JOIN list, not on where the fragment ends
  // up in the final SQL — with no join here, "id" looked unambiguous to
  // Drizzle and rendered bare, so Postgres resolved it against whichever
  // inner subquery table happened to also have an "id" column (attempts
  // does) instead of the real correlated mock_tests.id. Caught by a real
  // attempt count coming back 0 when it should have been 2.
  return db
    .select({
      id: mockTests.id,
      titleNe: mockTests.titleNe,
      titleEn: mockTests.titleEn,
      durationMinutes: mockTests.durationMinutes,
      examTitleNe: sql<string>`(select title_ne from exams where exams.id = mock_tests.exam_id)`,
      questionCount: sql<number>`(select count(*) from mock_test_questions where mock_test_questions.mock_test_id = mock_tests.id)`,
      attemptCount: sql<number>`(select count(*) from attempts where attempts.mock_test_id = mock_tests.id and attempts.finished_at is not null)`,
    })
    .from(mockTests)
    .orderBy(desc(mockTests.createdAt));
}

export async function getMockTest(mockTestId: string) {
  const [test] = await db.select().from(mockTests).where(eq(mockTests.id, mockTestId));
  return test ?? null;
}

/** Ordered, public-safe (no correct answers) question list for taking the test. */
export async function getMockTestQuestions(mockTestId: string) {
  return db
    .select({
      id: questions.id,
      stemNe: questions.stemNe,
      stemEn: questions.stemEn,
      options: questions.options,
    })
    .from(mockTestQuestions)
    .innerJoin(questions, eq(mockTestQuestions.questionId, questions.id))
    .where(eq(mockTestQuestions.mockTestId, mockTestId))
    .orderBy(asc(mockTestQuestions.sortOrder));
}

export async function startMockTestAttempt(userId: string, mockTestId: string, totalQuestions: number) {
  const [attempt] = await db
    .insert(attempts)
    .values({ userId, mockTestId, totalQuestions })
    .returning();
  return attempt;
}

/**
 * Where a student actually stands against everyone else who has taken this
 * mock test — not just their own score. Standard "percentile rank":
 * the share of other finishers this score beats or ties, excluding self
 * from the denominator comparison so a lone first attempt reads as 100th
 * percentile rather than an undefined 0/0.
 */
export async function getMockTestPercentile(mockTestId: string, score: number) {
  const finished = await db
    .select({ score: attempts.score })
    .from(attempts)
    .where(and(eq(attempts.mockTestId, mockTestId), isNotNull(attempts.finishedAt)));

  const total = finished.length;
  if (total <= 1) return 100;

  const lowerOrEqual = finished.filter((a) => (a.score ?? 0) <= score).length;
  return Math.round((100 * (lowerOrEqual - 1)) / (total - 1));
}

export type SectionBreakdown = {
  syllabusNodeId: string;
  titleNe: string;
  titleEn: string;
  correct: number;
  total: number;
};

/** Per-section accuracy for one finished attempt — not lifetime mastery,
 * just this attempt, grouped by each answered question's own chapter. */
export async function getSectionBreakdown(attemptId: string): Promise<SectionBreakdown[]> {
  const rows = await db
    .select({
      syllabusNodeId: syllabusNodes.id,
      titleNe: syllabusNodes.titleNe,
      titleEn: syllabusNodes.titleEn,
      isCorrect: attemptAnswers.isCorrect,
    })
    .from(attemptAnswers)
    .innerJoin(questions, eq(attemptAnswers.questionId, questions.id))
    .innerJoin(syllabusNodes, eq(questions.syllabusNodeId, syllabusNodes.id))
    .where(eq(attemptAnswers.attemptId, attemptId));

  const byNode = new Map<string, SectionBreakdown>();
  for (const row of rows) {
    const entry = byNode.get(row.syllabusNodeId) ?? {
      syllabusNodeId: row.syllabusNodeId,
      titleNe: row.titleNe,
      titleEn: row.titleEn,
      correct: 0,
      total: 0,
    };
    entry.total++;
    if (row.isCorrect) entry.correct++;
    byNode.set(row.syllabusNodeId, entry);
  }
  return [...byNode.values()];
}

export async function getQuestionsByIds(questionIds: string[]) {
  if (questionIds.length === 0) return [];
  return db.select().from(questions).where(inArray(questions.id, questionIds));
}

/** For the admin "add questions to this mock test" picker — every
 * published question under the test's exam, flagged with whether it's
 * already in this mock test so the UI can pre-check/exclude it. */
export async function getPublishedQuestionsForExam(examId: string, mockTestId: string) {
  const already = await db
    .select({ questionId: mockTestQuestions.questionId })
    .from(mockTestQuestions)
    .where(eq(mockTestQuestions.mockTestId, mockTestId));
  const alreadyIds = new Set(already.map((a) => a.questionId));

  const rows = await db
    .select({
      id: questions.id,
      stemNe: questions.stemNe,
      chapterNe: syllabusNodes.titleNe,
    })
    .from(questions)
    .innerJoin(syllabusNodes, eq(questions.syllabusNodeId, syllabusNodes.id))
    .where(and(eq(syllabusNodes.examId, examId), eq(questions.status, "published")));

  return rows.map((r) => ({ ...r, alreadyAdded: alreadyIds.has(r.id) }));
}
