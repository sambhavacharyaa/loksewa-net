"""The Claude API half of PLAN.md §6: the permanent, trust-critical
content (every explanation a student will ever read) is generated once,
ahead of time, through the Batch API — never on a request path. Python
port of the original src/ai/explain.ts; see
apps/questions/management/commands/generate_explanations.py for the
runner.

The human/AI boundary is enforced by what this module does NOT do: it
never sees or decides the correct answer. The question and its correct
option are given to it as fact; it only writes explanatory text around a
fact a human already verified.
"""

from pydantic import BaseModel, Field

from .models import Question

MODEL = "claude-opus-5-5"


class Distractor(BaseModel):
    option_key: str = Field(pattern="^[abcd]$")
    why_wrong_ne: str
    why_wrong_en: str


class ExplanationResponse(BaseModel):
    explanation_ne: str
    explanation_en: str
    simple_ne: str
    simple_en: str
    distractors: list[Distractor] = Field(min_length=4, max_length=4)


SYSTEM_PROMPT = """You write exam-prep explanations for Nepal Loksewa (Public Service Commission) candidates studying for the Kharidar, Nayab Subba and Adhikrit exams.

You are given a multiple-choice question, its four options, and which option is correct — verified by a human, never by you. Your job is only to explain, in both Nepali and English:
1. Why the correct answer is correct (a short, clear paragraph a student revising under time pressure can actually use — cite the relevant fact, date, article number, or rule directly rather than being vague).
2. A simpler, shorter version of that same explanation for a student who found the first one hard to follow — not just a shorter edit, but a plainer one.
3. Why each of the other three options is wrong, specifically — not just "incorrect," but what a candidate might confuse it with.

Write in natural, exam-register Nepali for the Nepali fields (not a stiff translation from English) and natural English for the English fields. Be factually precise — if you are not certain of a specific fact (an exact date, article number, or figure), say so plainly rather than inventing one with false confidence.

Respond with structured output matching the given schema. Nothing else."""


def _format_question_for_prompt(q: Question) -> str:
    lines = [f"Question: {q.stem_ne}"]
    for opt in q.options:
        lines.append(f"{opt['key'].upper()}) {opt['text_ne']}")
    correct = next((o for o in q.options if o["key"] == q.correct_option_key), None)
    correct_text = correct["text_ne"] if correct else ""
    lines.append(f"Correct answer: {q.correct_option_key.upper()}) {correct_text}")
    return "\n".join(lines)


def build_explanation_request(question: Question):
    """Builds one Batch API `Request`. `effort: "low"` — this is a
    writing task, not a reasoning one, so effort is the actual spend
    lever."""
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    return Request(
        custom_id=str(question.id),
        params=MessageCreateParamsNonStreaming(
            model=MODEL,
            max_tokens=2048,
            output_config={
                "effort": "low",
                "format": {"type": "json_schema", "schema": ExplanationResponse.model_json_schema()},
            },
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    # The only stable, repeated block — cache it; the
                    # question itself varies per request.
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": _format_question_for_prompt(question)}],
        ),
    )


def explanation_rows_from_response(question_id: str, parsed: ExplanationResponse) -> list[dict]:
    def distractors_for(lang: str) -> list[dict]:
        key = f"why_wrong_{lang}"
        return [{"option_key": d.option_key, "why_wrong": getattr(d, key)} for d in parsed.distractors]

    return [
        dict(question_id=question_id, locale="ne", level="standard", body=parsed.explanation_ne,
             distractor_notes=distractors_for("ne"), model=MODEL),
        dict(question_id=question_id, locale="en", level="standard", body=parsed.explanation_en,
             distractor_notes=distractors_for("en"), model=MODEL),
        dict(question_id=question_id, locale="ne", level="simple", body=parsed.simple_ne,
             distractor_notes=None, model=MODEL),
        dict(question_id=question_id, locale="en", level="simple", body=parsed.simple_en,
             distractor_notes=None, model=MODEL),
    ]
