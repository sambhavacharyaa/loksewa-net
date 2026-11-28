import { eq, sql } from "drizzle-orm";
import { db } from "@/db";
import { notices, reviewQueue, questions, explanations, posts, comments } from "@/db/schema";
import {
  approveNotice,
  rejectNotice,
  dismissExplanationReport,
  retireExplanation,
  dismissContentReport,
  hideContent,
} from "./actions";

export default async function ReviewPage() {
  const pending = await db
    .select({
      noticeId: sql<string>`${reviewQueue.payload}->>'noticeId'`,
      createdAt: reviewQueue.createdAt,
    })
    .from(reviewQueue)
    .where(sql`${reviewQueue.kind} = 'notice' and ${reviewQueue.status} = 'pending'`)
    .orderBy(reviewQueue.createdAt);

  const noticeRows = await Promise.all(
    pending.map(async (p) => {
      const [notice] = await db
        .select()
        .from(notices)
        .where(eq(notices.id, p.noticeId));
      return notice;
    }),
  );

  const visible = noticeRows.filter((n): n is NonNullable<typeof n> => !!n);

  const pendingReports = await db
    .select({
      reviewId: reviewQueue.id,
      questionId: sql<string>`${reviewQueue.payload}->>'questionId'`,
      note: sql<string | null>`${reviewQueue.payload}->>'note'`,
      createdAt: reviewQueue.createdAt,
    })
    .from(reviewQueue)
    .where(
      sql`${reviewQueue.kind} = 'explanation_report' and ${reviewQueue.status} = 'pending'`,
    )
    .orderBy(reviewQueue.createdAt);

  const reportRows = await Promise.all(
    pendingReports.map(async (r) => {
      const [question] = await db
        .select()
        .from(questions)
        .where(eq(questions.id, r.questionId));
      const [standardExplanation] = question
        ? await db
            .select()
            .from(explanations)
            .where(
              sql`${explanations.questionId} = ${question.id} and ${explanations.locale} = 'ne' and ${explanations.level} = 'standard'`,
            )
        : [];
      return { ...r, question, standardExplanation };
    }),
  );
  const visibleReports = reportRows.filter((r) => !!r.question);

  const pendingContentReports = await db
    .select({
      reviewId: reviewQueue.id,
      contentType: sql<"post" | "comment">`${reviewQueue.payload}->>'contentType'`,
      contentId: sql<string>`${reviewQueue.payload}->>'contentId'`,
      note: sql<string | null>`${reviewQueue.payload}->>'note'`,
      createdAt: reviewQueue.createdAt,
    })
    .from(reviewQueue)
    .where(sql`${reviewQueue.kind} = 'content_report' and ${reviewQueue.status} = 'pending'`)
    .orderBy(reviewQueue.createdAt);

  const contentReportRows = await Promise.all(
    pendingContentReports.map(async (r) => {
      if (r.contentType === "post") {
        const [post] = await db.select().from(posts).where(eq(posts.id, r.contentId));
        return { ...r, text: post?.body ?? null, found: !!post };
      }
      const [comment] = await db.select().from(comments).where(eq(comments.id, r.contentId));
      return { ...r, text: comment?.body ?? null, found: !!comment };
    }),
  );
  const visibleContentReports = contentReportRows.filter((r) => r.found);

  return (
    <div className="flex flex-col gap-10">
      <h1 className="text-xl font-semibold">Review queue</h1>

      <section>
        <h2 className="mb-4 text-lg font-semibold">
          Reported posts &amp; comments ({visibleContentReports.length})
        </h2>
        {visibleContentReports.length === 0 ? (
          <p className="text-sm text-muted">No reports waiting on review.</p>
        ) : (
          <div className="flex flex-col gap-4">
            {visibleContentReports.map((r) => (
              <div key={r.reviewId} className="rounded-lg border border-border bg-surface p-4">
                <p className="text-xs font-semibold text-muted">{r.contentType}</p>
                <p className="mt-1 text-sm" lang="ne">
                  {r.text}
                </p>
                {r.note && <p className="mt-2 text-xs text-muted">Note: {r.note}</p>}

                <form
                  action={async () => {
                    "use server";
                    await dismissContentReport(r.reviewId);
                  }}
                  className="mt-3 inline"
                >
                  <button className="rounded-md border border-border px-3 py-1.5 text-sm font-medium text-muted">
                    Dismiss
                  </button>
                </form>
                <form
                  action={async () => {
                    "use server";
                    await hideContent(r.reviewId, r.contentType, r.contentId);
                  }}
                  className="ml-2 inline"
                >
                  <button className="rounded-md border border-official px-3 py-1.5 text-sm font-medium text-official">
                    Hide {r.contentType}
                  </button>
                </form>
              </div>
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="mb-4 text-lg font-semibold">
          Reported explanations ({visibleReports.length})
        </h2>
        {visibleReports.length === 0 ? (
          <p className="text-sm text-muted">No reports waiting on review.</p>
        ) : (
          <div className="flex flex-col gap-4">
            {visibleReports.map((r) => (
              <div
                key={r.reviewId}
                className="rounded-lg border border-border bg-surface p-4"
              >
                <p className="font-medium" lang="ne">
                  {r.question!.stemNe}
                </p>
                {r.standardExplanation ? (
                  <p className="mt-2 text-sm" lang="ne">
                    {r.standardExplanation.body}
                  </p>
                ) : (
                  <p className="mt-2 text-xs text-muted">
                    No explanation currently stored for this question.
                  </p>
                )}
                {r.note && (
                  <p className="mt-2 text-xs text-muted">Note: {r.note}</p>
                )}

                <form
                  action={async () => {
                    "use server";
                    await dismissExplanationReport(r.reviewId);
                  }}
                  className="mt-3 inline"
                >
                  <button className="rounded-md border border-border px-3 py-1.5 text-sm font-medium text-muted">
                    Dismiss
                  </button>
                </form>
                <form
                  action={async () => {
                    "use server";
                    await retireExplanation(r.reviewId, r.question!.id);
                  }}
                  className="ml-2 inline"
                >
                  <button className="rounded-md border border-official px-3 py-1.5 text-sm font-medium text-official">
                    Retire explanation
                  </button>
                </form>
              </div>
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="mb-4 text-lg font-semibold">
          Notice review queue ({visible.length})
        </h2>

        {visible.length === 0 ? (
          <p className="text-sm text-muted">Nothing waiting on review.</p>
        ) : (
          <div className="flex flex-col gap-4">
            {visible.map((notice) => (
            <div
              key={notice.id}
              className="rounded-lg border border-border bg-surface p-4"
            >
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <p className="font-medium" lang="ne">
                    {notice.titleNe}
                  </p>
                  <p className="mt-1 text-xs text-muted">
                    PSC id {notice.sourceId} · scraped{" "}
                    {notice.createdAt.toISOString().slice(0, 10)}
                    {notice.publishedAt
                      ? ` · dated ${notice.publishedAt.toISOString().slice(0, 10)}`
                      : ""}
                  </p>
                </div>
                {notice.pdfUrl && (
                  <a
                    href={notice.pdfUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="shrink-0 whitespace-nowrap text-xs text-primary underline"
                  >
                    View PDF
                  </a>
                )}
              </div>

              {notice.summaryNe || notice.summaryEn ? (
                <div className="mt-3 rounded-md bg-surface-2 p-3 text-sm">
                  <p className="text-xs font-semibold text-muted">
                    AI summary · {notice.examTags.length > 0 ? notice.examTags.join(", ") : "no exam tag"}
                  </p>
                  {notice.summaryNe && <p className="mt-1" lang="ne">{notice.summaryNe}</p>}
                  {notice.summaryEn && <p className="mt-1 text-muted">{notice.summaryEn}</p>}
                </div>
              ) : (
                <p className="mt-3 text-xs text-muted">
                  No AI summary (Ollama unreachable or not yet processed) — reviewing from the raw title only.
                </p>
              )}

              <form
                action={async () => {
                  "use server";
                  await approveNotice(notice.id);
                }}
                className="mt-3 inline"
              >
                <button
                  type="submit"
                  className="rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground"
                >
                  Approve &amp; publish
                </button>
              </form>
              <form
                action={async () => {
                  "use server";
                  await rejectNotice(notice.id);
                }}
                className="ml-2 inline"
              >
                <button
                  type="submit"
                  className="rounded-md border border-border px-3 py-1.5 text-sm font-medium text-muted"
                >
                  Reject
                </button>
              </form>
            </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
