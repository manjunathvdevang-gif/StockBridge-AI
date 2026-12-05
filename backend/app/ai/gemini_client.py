"""Gemini AI integration with strict Pydantic validation & deterministic fallback."""
import json
import re
from typing import Any

from pydantic import ValidationError

from ..config import get_settings
from ..schemas.api import AIOrderExtraction, ExtractedItem

EXTRACTION_SYSTEM_PROMPT = """You are StockBridge AI Munim, an order parser for an Indian wholesale electrical distributor.
Extract structured product order lines from Kannada, Kanglish (Kannada+English), Hindi, Hinglish (Hindi+English), or English messages.
Return ONLY valid JSON matching:
{
  "items": [{"product_text": "<item name without qty>", "qty": <positive integer>}],
  "delivery": "<tomorrow|today|urgent|standard|specific window>",
  "language": "<kn|hi|en|kn-en|hi-en>",
  "translated_text": "<natural English translation>",
  "confidence": <0.0 to 1.0>,
  "extraction_status": "<ok|ambiguous>"
}
Rules:
- Never invent prices or stock numbers.
- If no clear quantity+item can be extracted, return items: [] and extraction_status: "ambiguous" with low confidence.
- Map regional words like pankha -> ceiling fan, patti/bulb -> LED bulb when clear, otherwise keep the product phrase concise."""


def _detect_language(text: str) -> str:
    lower = text.lower()
    if any("\u0c80" <= ch <= "\u0cff" for ch in text):
        return "kn"
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    kn_markers = ("anna", "mattu", "bekku", "beku", "naale", "ivattu", "namaskara", "haaki", "mele")
    hi_markers = ("bhaiya", "aur", "chahiye", "bhej", "kal", "aaj", "subah", "tak", "pankha", "bijli")
    has_kn = any(re.search(rf"\b{w}\b", lower) for w in kn_markers)
    has_hi = any(re.search(rf"\b{w}\b", lower) for w in hi_markers)
    if has_kn:
        return "kn-en"
    if has_hi:
        return "hi-en"
    return "en"


def _detect_delivery(text: str) -> str:
    lower = text.lower()
    if any(w in lower for w in ("naale", "kal", "tomorrow")):
        return "tomorrow"
    if any(w in lower for w in ("ivattu", "aaj", "today", "urgent", "turant")):
        return "today"
    return "standard"


def _translate_fallback(text: str, items: list[ExtractedItem], delivery: str, lang: str) -> str:
    if not items:
        return text
    item_desc = " and ".join(f"{it.qty} {it.product_text}" for it in items)
    if delivery in ("tomorrow", "today"):
        return f"Need {item_desc} {delivery}."
    return f"Need {item_desc}."


def fallback_extract_order(message: str, customer_aliases: list[str] | None = None) -> AIOrderExtraction:
    """Deterministic multilingual parser used when Gemini is unavailable or errors."""
    cleaned = message.strip()
    lang = _detect_language(cleaned)
    delivery = _detect_delivery(cleaned)

    # Split on connectors while preserving qty + product pairs
    stop_words = {
        "anna", "bhaiya", "sir", "ji", "namaskara", "hello", "hi",
        "naale", "kal", "tomorrow", "ivattu", "aaj", "today",
        "bekku", "beku", "chahiye", "bhej", "do", "please", "urgent",
        "subah", "tak", "credit", "mele", "haaki", "need", "want", "send",
    }
    segment_text = re.sub(r"\b(mattu|aur|and|plus|with)\b", ",", cleaned, flags=re.IGNORECASE)
    # Also split when a new number starts after words
    chunks = re.split(r"[,;\n]+", segment_text)

    extracted: list[ExtractedItem] = []
    pattern = re.compile(r"(\d+)\s+([a-zA-Z0-9\-\"\'\.\s]+?)(?=(?:\s+\d+\s+|$))")

    for chunk in chunks:
        chunk_s = chunk.strip()
        if not chunk_s:
            continue
        for match in pattern.finditer(chunk_s):
            qty = int(match.group(1))
            raw_phrase = match.group(2).strip(" .,-")
            words = [w for w in raw_phrase.split() if w.lower().strip(".,!?") not in stop_words]
            product_phrase = " ".join(words).strip(" .,-")
            if qty > 0 and product_phrase:
                extracted.append(ExtractedItem(product_text=product_phrase, qty=qty))

    if not extracted:
        return AIOrderExtraction(
            items=[],
            delivery=delivery,
            language=lang,
            translated_text=cleaned,
            confidence=0.35,
            extraction_status="ambiguous",
        )

    confidence = 0.91 if len(extracted) >= 1 else 0.65
    translated = _translate_fallback(cleaned, extracted, delivery, lang)
    return AIOrderExtraction(
        items=extracted,
        delivery=delivery,
        language=lang,
        translated_text=translated,
        confidence=confidence,
        extraction_status="fallback",
    )


def extract_order_with_gemini(
    message: str,
    customer_aliases: list[str] | None = None,
) -> AIOrderExtraction:
    settings = get_settings()
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        return fallback_extract_order(message, customer_aliases)

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        alias_hint = f"\nKnown customer aliases: {', '.join(customer_aliases)}" if customer_aliases else ""
        prompt = f"Customer message: {message}{alias_hint}"

        resp = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=EXTRACTION_SYSTEM_PROMPT,
                response_mime_type="application/json",
                temperature=0.1,
            ),
        )
        raw_text = (resp.text or "").strip()
        data: Any = json.loads(raw_text)
        parsed = AIOrderExtraction.model_validate(data)
        if not parsed.items:
            parsed.extraction_status = "ambiguous"
        if not parsed.translated_text:
            parsed.translated_text = _translate_fallback(
                message, parsed.items, parsed.delivery, parsed.language
            )
        return parsed
    except (ValidationError, json.JSONDecodeError, Exception):
        return fallback_extract_order(message, customer_aliases)


def transcribe_audio_with_gemini(audio_bytes: bytes, mime_type: str = "audio/webm") -> tuple[str, str]:
    """Transcribe customer voice note via Gemini when configured; deterministic demo fallback otherwise."""
    settings = get_settings()
    api_key = settings.GEMINI_API_KEY.strip()
    if api_key and audio_bytes and len(audio_bytes) > 64:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type or "audio/webm"),
                    "Transcribe this wholesale electrical order audio verbatim (Kannada/Hindi/English/code-mixed). Return only the transcript text.",
                ],
                config=types.GenerateContentConfig(temperature=0.0),
            )
            transcript = (resp.text or "").strip()
            if transcript:
                return transcript, "gemini"
        except Exception:
            pass

    return "Anna, 15 fans mattu 20 LED bulbs, naale bekku.", "fallback"


def explain_plans_with_gemini(order_summary: str, plans_payload: list[dict]) -> str | None:
    """Optional narrative explanation — never modifies numbers or stock availability."""
    settings = get_settings()
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        return None
    try:
        from google import genai

        client = genai.Client(api_key=api_key)
        prompt = (
            "Summarize the trade-offs of these deterministic fulfilment plans in 2 concise sentences "
            "for a wholesale electrical shop owner. Do not change any numbers.\n"
            f"Order: {order_summary}\nPlans: {json.dumps(plans_payload)}"
        )
        resp = client.models.generate_content(model=settings.GEMINI_MODEL, contents=prompt)
        return (resp.text or "").strip() or None
    except Exception:
        return None
