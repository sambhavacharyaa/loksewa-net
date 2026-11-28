import { db } from "@/db";
import { exams } from "@/db/schema";
import { BulkQuestionForm } from "./bulk-form";

export default async function BulkQuestionsPage() {
  const examList = await db.select().from(exams);

  return (
    <div>
      <h1 className="mb-1 text-lg font-semibold">Bulk-paste questions</h1>
      <p className="mb-4 text-sm text-muted">
        One block per question, separated by a blank line. Malformed blocks
        are skipped and reported — nothing silently fails.
      </p>
      <BulkQuestionForm exams={examList} />
    </div>
  );
}
