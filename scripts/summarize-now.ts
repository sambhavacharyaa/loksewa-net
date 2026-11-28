/**
 * Manual runner: processes the notice-summarize queue once, draining
 * whatever scrape-now.ts enqueued, without needing the long-running worker.
 *
 * Usage: npx tsx scripts/summarize-now.ts
 */
import "./env";
import { Worker } from "bullmq";
import { connection, QUEUE_NAMES } from "../src/worker/queues";
import { runSummarizeNotice } from "../src/worker/jobs/summarize-notice";
import type { SummarizeJobData } from "../src/worker/queues";

async function main() {
  const worker = new Worker<SummarizeJobData>(
    QUEUE_NAMES.noticeSummarize,
    async (job) => {
      console.log(`Summarizing notice ${job.data.noticeId}...`);
      await runSummarizeNotice(job.data.noticeId);
    },
    { connection },
  );

  let processed = 0;
  worker.on("completed", () => {
    processed++;
  });

  // Drain for a few seconds, then stop — this is a manual one-shot tool,
  // not a long-running process.
  await new Promise((resolve) => setTimeout(resolve, 5000));
  await worker.close();
  console.log(`Processed ${processed} job(s).`);
  await connection.quit();
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
