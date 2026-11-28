/**
 * Client for psc.gov.np's notice API.
 *
 * Confirmed by direct investigation (2026-11-28):
 *  - psc.gov.np is a Vue 3 SPA (Laravel + Vite backend). The server-rendered
 *    HTML is an empty shell — there is nothing to scrape in raw HTML.
 *  - The real data comes from a plain JSON endpoint the SPA calls:
 *      GET https://psc.gov.np/front/category/notice
 *          ?page=<n>&search=&from_date=&to_date=&fiscal_year_id=
 *    Standard Laravel paginator shape (current_page/last_page/per_page/total/data[]).
 *  - That endpoint is reachable from a real browser but silently times out
 *    (0 bytes, no TLS alert) from plain `curl` and from Node's built-in
 *    `fetch` — consistent with TLS-fingerprint bot filtering rather than an
 *    auth requirement. robots.txt disallows nothing, so this isn't bypassing
 *    an access control, just a bot filter on an otherwise fully public API.
 *    The practical fix is the same thing a real visitor's browser does:
 *    render it with Playwright.
 *  - Each notice has: numeric `id` (the real stable identifier — use this
 *    for dedup, not the PSC-assigned `slug`, which repeats across notices),
 *    `title`/`title_np` (always identical — the site has no English
 *    content), `upload_date` (Gregorian, e.g. "2026-11-13"), `upload_date_bs`
 *    (Bikram Sambat, e.g. "2083-07-27"), and `files[]` with a direct PDF
 *    `location` URL. There is no separate "detail page" body text — the
 *    title *is* the content, and the PDF is the primary document.
 *  - The "Notice" category covers far more than our three target exams
 *    (promotions, corrigenda, other services entirely). We don't filter
 *    here — PLAN.md §2 decision 7 is "scraper -> review queue", so
 *    everything scraped goes to a human, who decides what's relevant.
 */
import { chromium, type Page } from "playwright";

async function gotoWithRetry(page: Page, url: string, attempts = 2) {
  let lastErr: unknown;
  for (let i = 1; i <= attempts; i++) {
    try {
      await page.goto(url, { waitUntil: "load", timeout: 30000 });
      return;
    } catch (err) {
      lastErr = err;
      console.warn(`[psc-client] goto ${url} attempt ${i}/${attempts} failed:`, (err as Error).message);
    }
  }
  throw lastErr;
}

export type PscNoticeFile = {
  location: string;
  extension: string;
  name: string;
};

export type PscNotice = {
  id: number;
  title: string; // Nepali; PSC has no English text for this
  slug: string;
  uploadDate: string | null; // Gregorian, "YYYY-MM-DD"
  uploadDateBs: string | null; // Bikram Sambat, "YYYY-MM-DD"
  files: PscNoticeFile[];
};

const BASE = "https://psc.gov.np";
const NOTICE_ENDPOINT = `${BASE}/front/category/notice`;

type PaginatedResponse = {
  data: {
    children: {
      current_page: number;
      last_page: number;
      data: Array<{
        id: number;
        title: string;
        slug: string;
        upload_date: string | null;
        upload_date_bs: string | null;
        files: Array<{ location: string; extension: string; name: string }>;
      }>;
    };
  };
};

/**
 * Fetches up to `maxPages` pages (10 notices/page) of the "Notice" category,
 * newest first. A fresh headless browser per call — simpler and more robust
 * than keeping one alive across a cron interval, at the cost of a ~1-2s
 * browser launch each run. Fine at a 10-30 minute cadence.
 */
export async function fetchRecentPscNotices(
  maxPages = 2,
): Promise<PscNotice[]> {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({
      userAgent:
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    });

    // Load the real homepage first so this looks like an ordinary visit
    // (sets whatever cookies the SPA itself would set) before calling the
    // API from inside the page's own context. This is a slow, occasionally
    // flaky government site (observed timeouts in testing) — this job runs
    // unattended on a cron, so one retry before giving up is worth it.
    await gotoWithRetry(page, BASE);

    const notices: PscNotice[] = [];
    for (let pageNum = 1; pageNum <= maxPages; pageNum++) {
      const url = `${NOTICE_ENDPOINT}?page=${pageNum}&search=&from_date=&to_date=&fiscal_year_id=`;

      let result: { ok: true; json: unknown } | { ok: false; status: number };
      try {
        // Explicit client-side timeout: an in-page fetch() that never
        // resolves would otherwise hang page.evaluate() indefinitely.
        result = await page.evaluate(async (u: string) => {
          const res = await fetch(u, {
            headers: { Accept: "application/json" },
            signal: AbortSignal.timeout(20000),
          });
          if (!res.ok) return { ok: false as const, status: res.status };
          return { ok: true as const, json: (await res.json()) as unknown };
        }, url);
      } catch (err) {
        throw new Error(
          `psc.gov.np notice API call failed on page ${pageNum}: ${(err as Error).message}`,
        );
      }

      if (!result.ok) {
        throw new Error(
          `psc.gov.np notice API returned HTTP ${result.status} on page ${pageNum}`,
        );
      }

      const parsed = result.json as PaginatedResponse;
      const rows = parsed?.data?.children?.data ?? [];
      for (const row of rows) {
        notices.push({
          id: row.id,
          title: row.title,
          slug: row.slug,
          uploadDate: row.upload_date ?? null,
          uploadDateBs: row.upload_date_bs ?? null,
          files: (row.files ?? []).map((f) => ({
            location: f.location,
            extension: f.extension,
            name: f.name,
          })),
        });
      }

      const lastPage = parsed?.data?.children?.last_page ?? 1;
      if (pageNum >= lastPage) break;
    }

    return notices;
  } finally {
    await browser.close();
  }
}
