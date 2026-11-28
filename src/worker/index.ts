/**
 * Worker process entrypoint — run as its own container on VPS A
 * (docker-compose.yml's `worker` service). Processes the three queues
 * defined in queues.ts and schedules the recurring PSC scrape.
 *
 * This process never talks to VPS B directly except through
 * src/lib/ollama.ts, and never serves HTTP — the Next.js `app` service
 * handles all user-facing traffic.
 */
import "./env";
import { Worker } from "bullmq";
import { connection, QUEUE_NAMES, pscScrapeQueue } from "./queues";
import { runPscScrape } from "./jobs/scrape-psc";
import { runSummarizeNotice } from "./jobs/summarize-notice";
import { runSendPush } from "./jobs/send-push";
import type { SummarizeJobData, PushJobData } from "./queues";

const SCRAPE_INTERVAL_MS = 30 * 60 * 1000; // 30 minutes

async function main() {
  const scrapeWorker = new Worker(
    QUEUE_NAMES.pscScrape,
    async () => {
      const result = await runPscScrape();
      console.log(
        `[worker] psc-scrape: scanned ${result.scanned}, inserted ${result.inserted}`,
      );
      return result;
    },
    { connection },
  );

  const summarizeWorker = new Worker<SummarizeJobData>(
    QUEUE_NAMES.noticeSummarize,
    async (job) => {
      await runSummarizeNotice(job.data.noticeId);
    },
    { connection },
  );

  const pushWorker = new Worker<PushJobData>(
    QUEUE_NAMES.noticePush,
    async (job) => {
      const result = await runSendPush(job.data.noticeId);
      console.log(`[worker] notice-push:`, result);
    },
    { connection },
  );

  for (const w of [scrapeWorker, summarizeWorker, pushWorker]) {
    w.on("failed", (job, err) => {
      console.error(`[worker] job ${job?.queueName}#${job?.id} failed:`, err.message);
    });
  }

  // Idempotent — upserting with the same scheduler id just updates the
  // existing schedule rather than creating a duplicate, so this is safe to
  // run on every worker boot.
  await pscScrapeQueue.upsertJobScheduler(
    "psc-scrape-recurring",
    { every: SCRAPE_INTERVAL_MS },
    { name: "scrape" },
  );

  console.log("[worker] started. Scraping psc.gov.np every 30 minutes.");
}

main().catch((err) => {
  console.error("[worker] fatal:", err);
  process.exit(1);
});
