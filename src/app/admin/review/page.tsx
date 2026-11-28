import { eq, sql } from "drizzle-orm";
import { db } from "@/db";
import { notices, reviewQueue } from "@/db/schema";
import { approveNotice, rejectNotice } from "./actions";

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

  return (
    <div>
      <h1 className="mb-4 text-lg font-semibold">
        Notice review queue ({visible.length})
      </h1>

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
    </div>
  );
}
