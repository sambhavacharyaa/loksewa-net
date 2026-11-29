"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { createMockTestAction } from "../actions";

type Exam = { id: string; titleNe: string; titleEn: string };

export function NewMockForm({ exams }: { exams: Exam[] }) {
  const router = useRouter();
  const [examId, setExamId] = useState(exams[0]?.id ?? "");
  const [titleNe, setTitleNe] = useState("");
  const [titleEn, setTitleEn] = useState("");
  const [duration, setDuration] = useState(60);
  const [submitting, setSubmitting] = useState(false);

  async function submit() {
    if (!examId || !titleNe.trim() || !titleEn.trim() || duration <= 0) return;
    setSubmitting(true);
    try {
      const test = await createMockTestAction({
        examId,
        titleNe: titleNe.trim(),
        titleEn: titleEn.trim(),
        durationMinutes: duration,
      });
      router.push(`/admin/mocks/${test.id}`);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex max-w-md flex-col gap-3">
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
        Title (Nepali)
        <input
          value={titleNe}
          onChange={(e) => setTitleNe(e.target.value)}
          className="rounded-md border border-border bg-surface p-2"
        />
      </label>

      <label className="flex flex-col gap-1 text-sm">
        Title (English)
        <input
          value={titleEn}
          onChange={(e) => setTitleEn(e.target.value)}
          className="rounded-md border border-border bg-surface p-2"
        />
      </label>

      <label className="flex flex-col gap-1 text-sm">
        Duration (minutes)
        <input
          type="number"
          min={1}
          value={duration}
          onChange={(e) => setDuration(Number(e.target.value))}
          className="rounded-md border border-border bg-surface p-2"
        />
      </label>

      <button
        type="button"
        onClick={submit}
        disabled={submitting || !titleNe.trim() || !titleEn.trim()}
        className="self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
      >
        {submitting ? "…" : "Create — then add questions"}
      </button>
    </div>
  );
}
