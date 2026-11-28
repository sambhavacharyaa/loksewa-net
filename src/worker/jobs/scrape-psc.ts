import { db } from "../../db";
import { notices } from "../../db/schema";
import { slugify } from "../../lib/slugify";
import { fetchRecentPscNotices } from "../psc-client";
import { noticeSummarizeQueue } from "../queues";

/**
 * Scrapes recent PSC notices and inserts any not already in the DB.
 * Dedup is on `sourceId` (PSC's numeric notice id) via onConflictDoNothing
 * — cheap and correct even if two scrape runs overlap.
 *
 * Never publishes anything (PLAN.md §2 decision 7): every new row lands as
 * status='pending_review'. The summarize job (enqueued per new notice) adds
 * the AI summary and then — regardless of whether that AI call succeeded —
 * creates the review_queue entry a human actually acts on.
 */
export async function runPscScrape(maxPages = 2) {
  const scraped = await fetchRecentPscNotices(maxPages);

  let inserted = 0;
  for (const notice of scraped) {
    const slug = `${slugify(notice.title).slice(0, 60)}-${notice.id}`;
    const pdf = notice.files.find((f) => f.extension === "pdf");

    const rows = await db
      .insert(notices)
      .values({
        sourceId: String(notice.id),
        sourceUrl: pdf?.location ?? "https://psc.gov.np/category/notice",
        titleNe: notice.title,
        slug,
        bodyNe: notice.title, // PSC gives no separate body text — see psc-client.ts
        pdfUrl: pdf?.location ?? null,
        publishedAt: notice.uploadDate ? new Date(notice.uploadDate) : null,
        status: "pending_review",
      })
      .onConflictDoNothing({ target: notices.sourceId })
      .returning({ id: notices.id });

    if (rows.length > 0) {
      inserted++;
      await noticeSummarizeQueue.add("summarize", { noticeId: rows[0].id });
    }
  }

  return { scanned: scraped.length, inserted };
}
