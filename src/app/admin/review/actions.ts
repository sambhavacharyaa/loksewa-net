"use server";

import { eq, sql } from "drizzle-orm";
import { revalidatePath } from "next/cache";
import { auth } from "@/auth";
import { db } from "@/db";
import { notices, reviewQueue } from "@/db/schema";
import { noticePushQueue } from "@/worker/queues";

async function requireAdmin() {
  const session = await auth();
  if (!session?.user?.isAdmin) {
    throw new Error("Not authorized");
  }
  return session.user;
}

export async function approveNotice(noticeId: string) {
  const admin = await requireAdmin();

  await db
    .update(notices)
    .set({ status: "published", updatedAt: new Date() })
    .where(eq(notices.id, noticeId));

  await db
    .update(reviewQueue)
    .set({ status: "approved", reviewedBy: admin.id, reviewedAt: new Date() })
    .where(
      sql`${reviewQueue.kind} = 'notice' and ${reviewQueue.payload}->>'noticeId' = ${noticeId}`,
    );

  // Nobody waits on this — fire the push job and move on.
  await noticePushQueue.add("push", { noticeId });

  revalidatePath("/admin/review");
}

export async function rejectNotice(noticeId: string) {
  const admin = await requireAdmin();

  await db
    .update(notices)
    .set({ status: "rejected", updatedAt: new Date() })
    .where(eq(notices.id, noticeId));

  await db
    .update(reviewQueue)
    .set({ status: "rejected", reviewedBy: admin.id, reviewedAt: new Date() })
    .where(
      sql`${reviewQueue.kind} = 'notice' and ${reviewQueue.payload}->>'noticeId' = ${noticeId}`,
    );

  revalidatePath("/admin/review");
}
