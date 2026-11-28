/**
 * Shared BullMQ queue definitions. Imported both by the worker process
 * (src/worker/index.ts, which processes jobs) and by anything that needs
 * to enqueue one (e.g. the admin "approve" action enqueueing a push job).
 */
import { Queue } from "bullmq";
import IORedis from "ioredis";

const REDIS_URL = process.env.REDIS_URL;
if (!REDIS_URL) {
  throw new Error("REDIS_URL is not set.");
}

// maxRetriesPerRequest: null is BullMQ's documented requirement for the
// connection it's handed — without it, ioredis gives up retrying during a
// brief Redis restart and BullMQ's blocking commands fail outright.
export const connection = new IORedis(REDIS_URL, {
  maxRetriesPerRequest: null,
});

export const QUEUE_NAMES = {
  pscScrape: "psc-scrape",
  noticeSummarize: "notice-summarize",
  noticePush: "notice-push",
} as const;

export const pscScrapeQueue = new Queue(QUEUE_NAMES.pscScrape, { connection });
export const noticeSummarizeQueue = new Queue(QUEUE_NAMES.noticeSummarize, {
  connection,
});
export const noticePushQueue = new Queue(QUEUE_NAMES.noticePush, {
  connection,
});

export type SummarizeJobData = { noticeId: string };
export type PushJobData = { noticeId: string };
