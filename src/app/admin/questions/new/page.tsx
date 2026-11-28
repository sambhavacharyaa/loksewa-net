import { db } from "@/db";
import { exams } from "@/db/schema";
import { createQuestion } from "../actions";

export default async function NewQuestionPage() {
  const examList = await db.select().from(exams);

  return (
    <div>
      <h1 className="mb-4 text-lg font-semibold">New question</h1>

      <form
        action={async (formData) => {
          "use server";
          await createQuestion(formData);
        }}
        className="flex max-w-lg flex-col gap-3"
      >
        <label className="flex flex-col gap-1 text-sm">
          Exam
          <select
            name="examId"
            required
            className="rounded-md border border-border bg-surface p-2"
          >
            {examList.map((e) => (
              <option key={e.id} value={e.id}>
                {e.titleEn} ({e.titleNe})
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-sm">
          Chapter / topic
          <input
            name="chapter"
            required
            placeholder="e.g. नेपालको संविधान"
            className="rounded-md border border-border bg-surface p-2"
          />
          <span className="text-xs text-muted">
            Creates the chapter if it doesn&apos;t exist yet, or reuses it if it does.
          </span>
        </label>

        <label className="flex flex-col gap-1 text-sm">
          Question (Nepali)
          <textarea
            name="stemNe"
            required
            rows={3}
            className="rounded-md border border-border bg-surface p-2"
          />
        </label>

        {(["A", "B", "C", "D"] as const).map((label) => (
          <label key={label} className="flex flex-col gap-1 text-sm">
            Option {label}
            <input
              name={`option${label}`}
              required
              className="rounded-md border border-border bg-surface p-2"
            />
          </label>
        ))}

        <fieldset className="flex gap-4 text-sm">
          <legend className="mb-1 text-sm">Correct answer</legend>
          {(["a", "b", "c", "d"] as const).map((key) => (
            <label key={key} className="flex items-center gap-1">
              <input type="radio" name="correctOptionKey" value={key} required />
              {key.toUpperCase()}
            </label>
          ))}
        </fieldset>

        <button
          type="submit"
          className="mt-2 self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
        >
          Save &amp; publish
        </button>
      </form>
    </div>
  );
}
