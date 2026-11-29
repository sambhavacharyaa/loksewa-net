"use server";

import { revalidatePath } from "next/cache";
import { auth } from "@/auth";
import { createMockTest, addQuestionsToMockTest } from "@/db/mocktest";

async function requireAdmin() {
  const session = await auth();
  if (!session?.user?.isAdmin) throw new Error("Not authorized");
  return session.user;
}

export async function createMockTestAction(input: {
  examId: string;
  titleNe: string;
  titleEn: string;
  durationMinutes: number;
}) {
  await requireAdmin();
  const test = await createMockTest(input);
  revalidatePath("/admin/mocks");
  return test;
}

export async function addQuestionsAction(mockTestId: string, questionIds: string[]) {
  await requireAdmin();
  await addQuestionsToMockTest(mockTestId, questionIds);
  revalidatePath(`/admin/mocks/${mockTestId}`);
}
