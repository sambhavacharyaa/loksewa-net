"""Client for psc.gov.np's notice API — Python/Playwright port of the
original src/worker/psc-client.ts.

Confirmed by direct investigation (2026-11-28):
 - psc.gov.np is a Vue 3 SPA (Laravel + Vite backend). The server-rendered
   HTML is an empty shell — there is nothing to scrape in raw HTML.
 - The real data comes from a plain JSON endpoint the SPA calls:
     GET https://psc.gov.np/front/category/notice
         ?page=<n>&search=&from_date=&to_date=&fiscal_year_id=
   Standard Laravel paginator shape (current_page/last_page/per_page/total/data[]).
 - That endpoint is reachable from a real browser but silently times out
   from plain `requests`/`curl` — consistent with TLS-fingerprint bot
   filtering rather than an auth requirement. robots.txt disallows
   nothing, so this isn't bypassing an access control, just a bot filter
   on an otherwise fully public API. The fix is the same thing a real
   visitor's browser does: render it with Playwright.
 - Each notice has a numeric `id` (the stable identifier — used for
   dedup, not PSC's own `slug`, which repeats across notices),
   `title`/`title_np` (always identical), `upload_date` (Gregorian),
   `upload_date_bs` (Bikram Sambat), and `files[]` with a direct PDF
   `location` URL.
"""

BASE = "https://psc.gov.np"
NOTICE_ENDPOINT = f"{BASE}/front/category/notice"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def _goto_with_retry(page, url: str, attempts: int = 2) -> None:
    last_err = None
    for i in range(1, attempts + 1):
        try:
            page.goto(url, wait_until="load", timeout=30000)
            return
        except Exception as exc:  # noqa: BLE001 — genuinely any Playwright failure is retryable here
            last_err = exc
            print(f"[psc_client] goto {url} attempt {i}/{attempts} failed: {exc}", flush=True)
    raise last_err


def fetch_recent_psc_notices(max_pages: int = 2) -> list[dict]:
    """Fetches up to `max_pages` pages (10 notices/page) of the "Notice"
    category, newest first. A fresh headless browser per call — simpler
    than keeping one alive across a cron interval, at the cost of a
    ~1-2s browser launch each run. Fine at a 30-minute cadence."""
    from playwright.sync_api import sync_playwright

    notices: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(user_agent=USER_AGENT)
            _goto_with_retry(page, BASE)

            for page_num in range(1, max_pages + 1):
                url = f"{NOTICE_ENDPOINT}?page={page_num}&search=&from_date=&to_date=&fiscal_year_id="
                result = page.evaluate(
                    """async (u) => {
                        const res = await fetch(u, {
                            headers: { Accept: "application/json" },
                            signal: AbortSignal.timeout(20000),
                        });
                        if (!res.ok) return { ok: false, status: res.status };
                        return { ok: true, json: await res.json() };
                    }""",
                    url,
                )

                if not result.get("ok"):
                    raise RuntimeError(
                        f"psc.gov.np notice API returned HTTP {result.get('status')} on page {page_num}"
                    )

                children = (result.get("json") or {}).get("data", {}).get("children", {})
                rows = children.get("data", [])
                for row in rows:
                    notices.append(
                        {
                            "id": row["id"],
                            "title": row["title"],
                            "slug": row.get("slug"),
                            "upload_date": row.get("upload_date"),
                            "upload_date_bs": row.get("upload_date_bs"),
                            "files": [
                                {"location": f["location"], "extension": f.get("extension"), "name": f.get("name")}
                                for f in row.get("files", [])
                            ],
                        }
                    )

                last_page = children.get("last_page", 1)
                if page_num >= last_page:
                    break
        finally:
            browser.close()

    return notices
