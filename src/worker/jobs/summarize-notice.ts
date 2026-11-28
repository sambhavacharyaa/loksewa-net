import { eq, sql } from "drizzle-orm";
import { db } from "../../db";
import { notices, reviewQueue } from "../../db/schema";
import { summarizeNotice } from "../../lib/ollama";

/**
 * Adds an AI summary/exam-tags to a freshly-scraped notice (best effort —
 * see src/lib/ollama.ts), then always creates its review_queue entry so a
 * human sees it, with or without the AI summary.
 */
export async function runSummarizeNotice(noticeId: string) {
  const [notice] = await db
    .select()
    .from(notices)
    .where(eq(notices.id, noticeId));
  if (!notice) {
    console.warn(`[summarize-notice] notice ${noticeId} not found`);
    return;
  }

  const summary = await summarizeNotice(notice.titleNe);
  if (summary) {
    await db
      .update(notices)
      .set({
        summaryNe: summary.summaryNe,
        summaryEn: summary.summaryEn,
        examTags: summary.examTags,
        updatedAt: new Date(),
      })
      .where(eq(notices.id, noticeId));
  }

  // Idempotent: a retried job (or a re-run manual script) shouldn't create
  // a second review_queue row for the same notice.
  const [existing] = await db
    .select({ id: reviewQueue.id })
    .from(reviewQueue)
    .where(
      sql`${reviewQueue.kind} = 'notice' and ${reviewQueue.payload}->>'noticeId' = ${noticeId}`,
    );

  if (!existing) {
    await db.insert(reviewQueue).values({
      kind: "notice",
      payload: { noticeId },
      status: "pending",
    });
  }
}
