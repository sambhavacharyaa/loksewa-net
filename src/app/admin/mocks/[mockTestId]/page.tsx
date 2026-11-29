import { notFound } from "next/navigation";
import {
  getMockTest,
  getMockTestQuestions,
  getPublishedQuestionsForExam,
} from "@/db/mocktest";
import { AddQuestionsForm } from "./add-questions-form";

export default async function AdminMockTestPage({
  params,
}: {
  params: Promise<{ mockTestId: string }>;
}) {
  const { mockTestId } = await params;
  const test = await getMockTest(mockTestId);
  if (!test) notFound();

  const currentQuestions = await getMockTestQuestions(mockTestId);
  const candidates = await getPublishedQuestionsForExam(test.examId, mockTestId);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-lg font-semibold" lang="ne">
          {test.titleNe}
        </h1>
        <p className="text-sm text-muted">{test.durationMinutes} min</p>
      </div>

      <section>
        <h2 className="mb-2 text-sm font-semibold">
          Current questions ({currentQuestions.length})
        </h2>
        {currentQuestions.length === 0 ? (
          <p className="text-sm text-muted">No questions added yet.</p>
        ) : (
          <ol className="flex flex-col gap-1 text-sm">
            {currentQuestions.map((q, i) => (
              <li key={q.id} lang="ne">
                {i + 1}. {q.stemNe}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section>
        <h2 className="mb-2 text-sm font-semibold">Add questions</h2>
        <AddQuestionsForm mockTestId={mockTestId} candidates={candidates} />
      </section>
    </div>
  );
}
