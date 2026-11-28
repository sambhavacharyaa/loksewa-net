"use server";

import { eq, sql } from "drizzle-orm";
import { revalidatePath } from "next/cache";
import { auth } from "@/auth";
import { db } from "@/db";
import { notices, reviewQueue, explanations, posts, comments } from "@/db/schema";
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

/**
 * The reviewed explanation stays as-is — the report was a false alarm, or
 * worth noting but not worth pulling. One moderation surface for scraped
 * notices, reported explanations and crowd submissions (PLAN.md §5 note).
 */
export async function dismissExplanationReport(reviewQueueId: string) {
  const admin = await requireAdmin();
  await db
    .update(reviewQueue)
    .set({ status: "approved", reviewedBy: admin.id, reviewedAt: new Date() })
    .where(eq(reviewQueue.id, reviewQueueId));
  revalidatePath("/admin/review");
}

/**
 * Pulls the flagged explanation entirely — the quiz UI falls back to its
 * honest "no explanation yet" state (same as before Phase 3 ran) until the
 * batch job is re-run for this question. No partial-edit UI exists yet;
 * retiring a bad explanation is safer than leaving it live.
 */
export async function retireExplanation(reviewQueueId: string, questionId: string) {
  const admin = await requireAdmin();

  await db.delete(explanations).where(eq(explanations.questionId, questionId));

  await db
    .update(reviewQueue)
    .set({ status: "approved", reviewedBy: admin.id, reviewedAt: new Date() })
    .where(eq(reviewQueue.id, reviewQueueId));

  revalidatePath("/admin/review");
}

/** Reviewed and left as-is — the report was a false alarm. */
export async function dismissContentReport(reviewQueueId: string) {
  const admin = await requireAdmin();
  await db
    .update(reviewQueue)
    .set({ status: "approved", reviewedBy: admin.id, reviewedAt: new Date() })
    .where(eq(reviewQueue.id, reviewQueueId));
  revalidatePath("/admin/review");
}

/**
 * Hides the content (status = 'hidden') rather than deleting it — the row
 * stays for audit (who posted it, who reported it) instead of vanishing,
 * same reasoning as retireExplanation.
 */
export async function hideContent(
  reviewQueueId: string,
  contentType: "post" | "comment",
  contentId: string,
) {
  const admin = await requireAdmin();

  if (contentType === "post") {
    await db.update(posts).set({ status: "hidden", updatedAt: new Date() }).where(eq(posts.id, contentId));
  } else {
    await db.update(comments).set({ status: "hidden" }).where(eq(comments.id, contentId));
  }

  await db
    .update(reviewQueue)
    .set({ status: "approved", reviewedBy: admin.id, reviewedAt: new Date() })
    .where(eq(reviewQueue.id, reviewQueueId));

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
