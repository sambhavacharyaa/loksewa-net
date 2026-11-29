import Link from "next/link";
import { listMockTests } from "@/db/mocktest";

export default async function AdminMocksPage() {
  const tests = await listMockTests();

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-lg font-semibold">Mock tests ({tests.length})</h1>
        <Link
          href="/admin/mocks/new"
          className="rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground"
        >
          + New
        </Link>
      </div>

      <div className="flex flex-col gap-2">
        {tests.map((test) => (
          <Link
            key={test.id}
            href={`/admin/mocks/${test.id}`}
            className="flex items-center justify-between gap-4 rounded-md border border-border bg-surface p-3 hover:bg-surface-2"
          >
            <div>
              <p className="font-medium" lang="ne">
                {test.titleNe}
              </p>
              <p className="text-xs text-muted">
                {test.examTitleNe} · {test.durationMinutes} min · {test.questionCount} questions ·{" "}
                {test.attemptCount} taken
              </p>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
