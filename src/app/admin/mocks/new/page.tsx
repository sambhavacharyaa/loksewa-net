import { db } from "@/db";
import { exams } from "@/db/schema";
import { NewMockForm } from "./new-mock-form";

export default async function NewMockTestPage() {
  const examList = await db.select().from(exams);
  return (
    <div>
      <h1 className="mb-4 text-lg font-semibold">New mock test</h1>
      <NewMockForm exams={examList} />
    </div>
  );
}
