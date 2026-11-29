"""Thin client for Ollama on VPS B, used only for work nobody is waiting
on (notice summarise + exam-tag). Deliberately best-effort — ported
verbatim from the original src/lib/ollama.ts: OLLAMA_BASE_URL points at a
private VPS unreachable from a laptop or CI, so every call here can fail
and none of that should ever block a notice from reaching the review
queue. Returns None on any failure rather than raising."""

import json

import requests
from django.conf import settings

KNOWN_EXAM_SLUGS = {"kharidar", "nayab-subba", "adhikrit"}

SYSTEM_PROMPT = """You summarise Nepal Public Service Commission (Loksewa) notices for exam candidates.
Given a notice title in Nepali, respond with ONLY a JSON object, no other text:
{
  "summary_ne": "one plain-Nepali sentence restating what this notice is about",
  "summary_en": "one English sentence translating the same thing",
  "exam_tags": ["kharidar", "nayab-subba", "adhikrit"]  // only the ones this notice actually relates to; empty array if none apply
}
exam_tags must only ever contain values from: "kharidar", "nayab-subba", "adhikrit"."""


def summarize_notice(title_ne: str) -> dict | None:
    if not settings.OLLAMA_BASE_URL:
        print("[ollama] OLLAMA_BASE_URL not set — skipping summarise.", flush=True)
        return None

    try:
        res = requests.post(
            f"{settings.OLLAMA_BASE_URL}/api/chat",
            json={
                "model": settings.OLLAMA_MODEL,
                "stream": False,
                "format": "json",
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": title_ne},
                ],
            },
            timeout=120,
        )
        if not res.ok:
            print(f"[ollama] HTTP {res.status_code} from {settings.OLLAMA_BASE_URL}", flush=True)
            return None

        content = res.json().get("message", {}).get("content")
        if not content:
            print("[ollama] response had no message content", flush=True)
            return None

        parsed = json.loads(content)
        if not isinstance(parsed, dict) or "summary_ne" not in parsed or "summary_en" not in parsed:
            print("[ollama] response failed schema validation", flush=True)
            return None

        return {
            "summary_ne": parsed["summary_ne"],
            "summary_en": parsed["summary_en"],
            "exam_tags": [t for t in parsed.get("exam_tags", []) if t in KNOWN_EXAM_SLUGS],
        }
    except Exception as exc:  # network, timeout, malformed JSON — all best-effort
        print(f"[ollama] summarize_notice failed: {exc}", flush=True)
        return None
