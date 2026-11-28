"use client";

import { useState } from "react";
import { createBulkQuestions } from "../actions";

const PLACEHOLDER = `Q: नेपालको संविधान कुन मितिमा जारी भएको हो ?
A: २०७२ असोज ३
B: २०७२ साउन १६
C: २०७३ वैशाख १
D: २०७१ चैत १५
ANSWER: A

Q: नेपालमा कति प्रदेश छन् ?
A: ५
B: ६
C: ७
D: ८
ANSWER: C`;

type Exam = { id: string; titleNe: string; titleEn: string };

export function BulkQuestionForm({ exams }: { exams: Exam[] }) {
  const [examId, setExamId] = useState(exams[0]?.id ?? "");
  const [chapter, setChapter] = useState("");
  const [raw, setRaw] = useState("");
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<Awaited<
    ReturnType<typeof createBulkQuestions>
  > | null>(null);

  async function submit() {
    if (!examId || !chapter.trim() || !raw.trim()) return;
    setPending(true);
    try {
      const r = await createBulkQuestions(examId, chapter.trim(), raw);
      setResult(r);
      if (r.errors.length === 0) setRaw("");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col gap-3">
      <label className="flex flex-col gap-1 text-sm">
        Exam
        <select
          value={examId}
          onChange={(e) => setExamId(e.target.value)}
          className="rounded-md border border-border bg-surface p-2"
        >
          {exams.map((e) => (
            <option key={e.id} value={e.id}>
              {e.titleEn} ({e.titleNe})
            </option>
          ))}
        </select>
      </label>

      <label className="flex flex-col gap-1 text-sm">
        Chapter / topic
        <input
          value={chapter}
          onChange={(e) => setChapter(e.target.value)}
          placeholder="e.g. नेपालको संविधान"
          className="rounded-md border border-border bg-surface p-2"
        />
      </label>

      <label className="flex flex-col gap-1 text-sm">
        Paste questions
        <textarea
          value={raw}
          onChange={(e) => setRaw(e.target.value)}
          placeholder={PLACEHOLDER}
          rows={14}
          className="rounded-md border border-border bg-surface p-2 font-mono text-xs"
        />
      </label>

      <button
        type="button"
        onClick={submit}
        disabled={pending || !examId || !chapter.trim() || !raw.trim()}
        className="self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
      >
        {pending ? "Importing…" : "Import"}
      </button>

      {result && (
        <div className="rounded-md border border-border bg-surface-2 p-3 text-sm">
          <p className="font-medium text-good">
            Inserted {result.inserted} question(s).
          </p>
          {result.preetiWarnings.length > 0 && (
            <p className="mt-1 text-xs text-warn">
              Block(s) {result.preetiWarnings.join(", ")} look like
              non-Unicode (Preeti) Nepali — check them before trusting what
              was imported.
            </p>
          )}
          {result.errors.length > 0 && (
            <div className="mt-1 text-xs text-official">
              <p>Skipped block(s):</p>
              <ul className="list-disc pl-4">
                {result.errors.map((e) => (
                  <li key={e.block}>
                    Block {e.block}: {e.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
