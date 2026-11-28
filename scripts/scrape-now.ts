/**
 * Manual, one-shot runner for the PSC scrape — doesn't need the worker
 * process running. Useful for testing and for a manual backfill.
 *
 * Usage: npx tsx scripts/scrape-now.ts [maxPages]
 */
import "./env";
import { runPscScrape } from "../src/worker/jobs/scrape-psc";
import { connection } from "../src/worker/queues";

async function main() {
  const maxPages = Number(process.argv[2] ?? 2);
  console.log(`Scraping up to ${maxPages} page(s) of psc.gov.np notices...`);
  const result = await runPscScrape(maxPages);
  console.log(`Scanned: ${result.scanned}`);
  console.log(`Newly inserted: ${result.inserted}`);
  await connection.quit();
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
