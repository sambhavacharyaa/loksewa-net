import Link from "next/link";
import { desc, eq } from "drizzle-orm";
import { db } from "@/db";
import { questions, syllabusNodes, exams } from "@/db/schema";
import { setQuestionStatus, deleteQuestion } from "./actions";

export default async function QuestionsPage() {
  const rows = await db
    .select({
      id: questions.id,
      stemNe: questions.stemNe,
      status: questions.status,
      source: questions.source,
      chapterNe: syllabusNodes.titleNe,
      examTitleNe: exams.titleNe,
      createdAt: questions.createdAt,
    })
    .from(questions)
    .innerJoin(syllabusNodes, eq(questions.syllabusNodeId, syllabusNodes.id))
    .innerJoin(exams, eq(syllabusNodes.examId, exams.id))
    .orderBy(desc(questions.createdAt))
    .limit(200);

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-lg font-semibold">Questions ({rows.length})</h1>
        <div className="flex gap-2">
          <Link
            href="/admin/questions/new"
            className="rounded-md border border-border px-3 py-1.5 text-sm font-medium hover:bg-surface-2"
          >
            + New
          </Link>
          <Link
            href="/admin/questions/bulk"
            className="rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground"
          >
            Bulk paste
          </Link>
        </div>
      </div>

      {rows.length === 0 ? (
        <p className="text-sm text-muted">
          No questions yet. Add one by hand, bulk-paste a few, or run{" "}
          <code>npm run import:excel</code> once the real content file is in hand.
        </p>
      ) : (
        <div className="flex flex-col gap-2">
          {rows.map((q) => (
            <div
              key={q.id}
              className="flex items-start justify-between gap-4 rounded-md border border-border bg-surface p-3"
            >
              <div className="min-w-0">
                <p className="text-sm" lang="ne">
                  {q.stemNe}
                </p>
                <p className="mt-1 text-xs text-muted">
                  {q.examTitleNe} · {q.chapterNe} · {q.source} ·{" "}
                  <span
                    className={
                      q.status === "published"
                        ? "text-good"
                        : q.status === "retired"
                          ? "text-muted"
                          : "text-warn"
                    }
                  >
                    {q.status}
                  </span>
                </p>
              </div>
              <div className="flex shrink-0 gap-2">
                {q.status !== "published" && (
                  <form
                    action={async () => {
                      "use server";
                      await setQuestionStatus(q.id, "published");
                    }}
                  >
                    <button className="text-xs text-primary underline">
                      Publish
                    </button>
                  </form>
                )}
                {q.status !== "retired" && (
                  <form
                    action={async () => {
                      "use server";
                      await setQuestionStatus(q.id, "retired");
                    }}
                  >
                    <button className="text-xs text-muted underline">
                      Retire
                    </button>
                  </form>
                )}
                <form
                  action={async () => {
                    "use server";
                    await deleteQuestion(q.id);
                  }}
                >
                  <button className="text-xs text-official underline">
                    Delete
                  </button>
                </form>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
