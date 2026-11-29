import datetime
import uuid

from celery import shared_task
from django.utils import timezone

from apps.common.slugify import slugify

from .models import Notice, NoticeStatus, ReviewKind, ReviewQueueItem, ReviewStatus
from .psc_client import fetch_recent_psc_notices


@shared_task
def scrape_psc_notices(max_pages: int = 2) -> dict:
    """Scrapes recent PSC notices and inserts any not already in the DB.
    Dedup is on source_id (PSC's numeric notice id). Never publishes
    anything — every new row lands as pending_review; summarize_notice is
    queued per new notice, and it (not this task) creates the
    review_queue entry a human actually acts on, with or without an AI
    summary — ported from the original src/worker/jobs/scrape-psc.ts."""
    scraped = fetch_recent_psc_notices(max_pages)

    inserted = 0
    for item in scraped:
        source_id = str(item["id"])
        if Notice.objects.filter(source_id=source_id).exists():
            continue

        pdf = next((f for f in item["files"] if f.get("extension") == "pdf"), None)
        slug = f"{slugify(item['title'])[:60]}-{item['id']}"
        published_at = (
            datetime.datetime.fromisoformat(item["upload_date"]).replace(tzinfo=timezone.get_current_timezone())
            if item.get("upload_date")
            else None
        )

        notice = Notice.objects.create(
            id=uuid.uuid4(),
            source_id=source_id,
            source_url=(pdf["location"] if pdf else "https://psc.gov.np/category/notice"),
            title_ne=item["title"],
            slug=slug,
            body_ne=item["title"],  # PSC gives no separate body text — see psc_client.py
            pdf_url=pdf["location"] if pdf else None,
            published_at=published_at,
            status=NoticeStatus.PENDING_REVIEW,
        )
        inserted += 1
        summarize_notice.delay(str(notice.id))

    return {"scanned": len(scraped), "inserted": inserted}


@shared_task
def summarize_notice(notice_id: str) -> None:
    """Adds an AI summary/exam-tags to a freshly-scraped notice (best
    effort), then always creates its review_queue entry so a human sees
    it, with or without the AI summary."""
    from .ollama_client import summarize_notice as call_ollama

    try:
        notice = Notice.objects.get(id=notice_id)
    except Notice.DoesNotExist:
        print(f"[summarize_notice] notice {notice_id} not found", flush=True)
        return

    summary = call_ollama(notice.title_ne)
    if summary:
        notice.summary_ne = summary["summary_ne"]
        notice.summary_en = summary["summary_en"]
        notice.exam_tags = summary["exam_tags"]
        notice.save()

    # Idempotent: a retried task shouldn't create a second review_queue
    # row for the same notice.
    exists = ReviewQueueItem.objects.filter(kind=ReviewKind.NOTICE, payload__notice_id=str(notice_id)).exists()
    if not exists:
        ReviewQueueItem.objects.create(
            kind=ReviewKind.NOTICE, payload={"notice_id": str(notice_id)}, status=ReviewStatus.PENDING
        )
