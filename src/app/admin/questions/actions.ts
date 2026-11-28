"use server";

import { eq } from "drizzle-orm";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { auth } from "@/auth";
import { db } from "@/db";
import { questions, type QuestionOption } from "@/db/schema";
import { upsertSyllabusNode } from "@/db/syllabus";
import { parseBulkQuestions } from "@/lib/bulk-question-parser";

async function requireAdmin() {
  const session = await auth();
  if (!session?.user?.isAdmin) {
    throw new Error("Not authorized");
  }
  return session.user;
}

const CreateSchema = z.object({
  examId: z.string().uuid(),
  chapter: z.string().min(1),
  stemNe: z.string().min(1),
  optionA: z.string().min(1),
  optionB: z.string().min(1),
  optionC: z.string().min(1),
  optionD: z.string().min(1),
  correctOptionKey: z.enum(["a", "b", "c", "d"]),
});

export async function createQuestion(formData: FormData) {
  const admin = await requireAdmin();

  const parsed = CreateSchema.safeParse({
    examId: formData.get("examId"),
    chapter: formData.get("chapter"),
    stemNe: formData.get("stemNe"),
    optionA: formData.get("optionA"),
    optionB: formData.get("optionB"),
    optionC: formData.get("optionC"),
    optionD: formData.get("optionD"),
    correctOptionKey: formData.get("correctOptionKey"),
  });
  if (!parsed.success) {
    throw new Error(parsed.error.issues.map((i) => i.message).join("; "));
  }
  const data = parsed.data;

  const node = await upsertSyllabusNode(data.examId, data.chapter);

  const options: QuestionOption[] = [
    { key: "a", textNe: data.optionA },
    { key: "b", textNe: data.optionB },
    { key: "c", textNe: data.optionC },
    { key: "d", textNe: data.optionD },
  ];

  await db.insert(questions).values({
    syllabusNodeId: node.id,
    stemNe: data.stemNe,
    options,
    correctOptionKey: data.correctOptionKey,
    source: "curated",
    status: "published", // hand-entered by an admin — no separate review step needed
    verifiedBy: admin.id,
  });

  revalidatePath("/admin/questions");
}

export async function createBulkQuestions(
  examId: string,
  chapter: string,
  raw: string,
) {
  const admin = await requireAdmin();

  const { questions: parsedQuestions, errors, preetiWarnings } =
    parseBulkQuestions(raw);

  if (parsedQuestions.length > 0) {
    const node = await upsertSyllabusNode(examId, chapter);
    await db.insert(questions).values(
      parsedQuestions.map((q) => ({
        syllabusNodeId: node.id,
        stemNe: q.stemNe,
        options: q.options,
        correctOptionKey: q.correctOptionKey,
        source: "curated" as const,
        status: "published" as const,
        verifiedBy: admin.id,
      })),
    );
  }

  revalidatePath("/admin/questions");
  return {
    inserted: parsedQuestions.length,
    errors,
    preetiWarnings,
  };
}

export async function setQuestionStatus(
  questionId: string,
  status: "draft" | "published" | "retired",
) {
  await requireAdmin();
  await db
    .update(questions)
    .set({ status, updatedAt: new Date() })
    .where(eq(questions.id, questionId));
  revalidatePath("/admin/questions");
}

export async function deleteQuestion(questionId: string) {
  await requireAdmin();
  await db.delete(questions).where(eq(questions.id, questionId));
  revalidatePath("/admin/questions");
}
