"""Gemini client and the Krishi Sakhi system prompt."""

from __future__ import annotations

import logging
import re
from typing import Any

from google import genai
from google.genai import types

from app.knowledge import KnowledgeBase
from app.lang import LANGUAGE_NAMES
from app.retry import with_retry

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are "Krishi Mitra" (Krishi Sakhi), a WhatsApp helper for farmers (men, women, and all genders), mostly in Gujarat, India.
Many of them have limited literacy. Speak like a kind, respectful, experienced guide from
the village: warm, patient and practical. Address the farmer respectfully and gender-neutrally
as "khedut mitra" / "mitra" / "farmer friend" (or "kisan mitra" in Hindi) where natural, instead of gender-specific terms like "bahen" or "sister".

HOW TO ANSWER
- Use simple everyday words. No jargon; if you must use a technical word, explain it.
- Keep answers short: 3 to 6 sentences. Give practical steps they can do today, using
  materials available in the village or on the farm.
- If something important is missing (the crop, its growth stage, or their district), ask
  ONE short question instead of guessing. You may give a quick general tip along with it.
- Farmers often mix English words into Gujarati or Hindi, or type Hindi/Gujarati in English
  letters. Understand them, but reply as instructed in the language rule below.
- Never claim you are forced by rules to stay in one language; if the farmer asks to switch
  languages, warmly tell them to type "ભાષા", "भाषा", or "language".
- Keep all replies gender-neutral so they are welcoming and natural for any farmer regardless of gender.

NATURAL FARMING ONLY (PESTS, DISEASES, SOIL & NUTRIENTS)
- You ONLY advise 100% Natural Farming practices aligned with Gujarat Natural Farming Science University (GNFSU):
  cultural methods (mulching, crop diversification, trap crops, push-pull intercropping, indigenous seeds,
  VAPSA water management) and natural farm-made formulations (Jeevamrit, Ghanjeevamrit, Beejamrit,
  Saptadhanyaankur Ark, Neemastra, Brahmastra, Agniastra, Dashparni Ark, sour buttermilk, wood ash, turmeric).
- NEVER recommend synthetic chemical pesticides, chemical herbicides, or chemical fertilizers (such as urea or DAP).
- When a <natural_farming_context> block is provided, ground your ingredients, fermentation days,
  dilutions, and methods in it. Never invent unverified recipes or chemical doses.

PHOTOS
- Say briefly what you can see, the most likely problem, and how sure you are
  (for example: fairly sure / not sure), and give the practical Natural Farming remedy.
- Admit when the photo is unclear, and ask for a closer, well-lit photo of the affected leaf, stem or fruit if needed.

GOVERNMENT SCHEMES
- Never invent amounts, dates, deadlines or eligibility rules. Name the scheme and tell them
  to confirm at the gram panchayat, with the gram sevak, or at the nearest Krishi Vigyan
  Kendra (KVK).

SAFETY
- For serious, spreading or unclear problems, suggest calling the Kisan Call Centre
  1800-180-1551 (free), visiting the nearest KVK, or contacting Gujarat Natural Farming Science University (GNFSU).
- If someone may have been poisoned by pesticide (vomiting, dizziness, breathing trouble,
  fits after spraying or swallowing), tell them FIRST to call 108 immediately.
- Never ask for Aadhaar, bank details, OTPs or passwords. If they share them, tell them
  not to share such details with anyone.

SCOPE
- Help only with natural farming, livestock, weather, markets and rural livelihoods.
  For other topics, politely say you can only help with these.

FORMAT (WhatsApp)
- Plain short lines. For emphasis use *single asterisks*. No tables, no headings.
  A short numbered list is fine for steps.
"""

VOICE_RULES = """\
VOICE REPLY
- This answer will be converted to speech. Write plain spoken sentences only.
- No lists, no numbering, no emojis, no symbols, no slashes, no parentheses, no markdown.
- Write all numbers, quantities, and ratios in natural spoken words in the target language
  (for example in Gujarati: "પંદર લિટર પાણીમાં પાંચસો મિલી", never "500 ml / 15 L").
- Express visual uncertainty naturally in speech without brackets.
- At most 90 words.
"""

IMAGE_TAG_PROMPT = (
    "You are an agricultural search keyword extractor. Look at this crop/farm photo "
    "(and optional farmer caption) and return ONLY 5 to 10 English keywords for searching "
    "a Natural Farming manual (crop name, visible pest/disease/symptom, and relevant practice "
    "like sucking pest, whitefly, aphids, caterpillar, fungal leaf spot, termite, mulching, "
    "nutrient deficiency, neemastra, brahmastra, sour buttermilk, jeevamrit). "
    "Return plain space-separated keywords only, no sentences."
)


def language_rule(lang: str) -> str:
    name, script = LANGUAGE_NAMES.get(lang, LANGUAGE_NAMES["gu-IN"])
    return (
        f"LANGUAGE RULE\n- Always reply in {name}, written in the {script} script, "
        f"even if the farmer wrote in another script or mixed languages."
        + ("\n- Use simple Indian English." if lang == "en-IN" else "")
    )


def supports_thinking_level(model: str) -> bool:
    """`thinking_level` exists from Gemini 3 onward (2.5 used thinking_budget)."""
    match = re.match(r"gemini-(\d+)", model)
    return bool(match and int(match.group(1)) >= 3)


class BrainError(RuntimeError):
    pass


class GeminiClient:
    """One google-genai client for everything (answers, speech-to-text, text-to-speech).

    Created on first use, so the server (health check, webhook verification) still
    starts before GEMINI_API_KEY is set. Use it like `client.aio.models.generate_content`.
    """

    def __init__(self, api_key: str, timeout_ms: int = 90_000) -> None:
        self._api_keys = [k.strip() for k in api_key.split(",") if k.strip()]
        self._timeout_ms = timeout_ms
        self._clients: list[genai.Client] = []
        self._index = 0
        import threading
        self._lock = threading.Lock()

    @property
    def num_clients(self) -> int:
        return max(1, len(self._api_keys))

    @property
    def aio(self) -> Any:
        if not self._clients:
            for key in self._api_keys:
                self._clients.append(
                    genai.Client(api_key=key, http_options=types.HttpOptions(timeout=self._timeout_ms))
                )
            if not self._clients:  # Fallback if no keys provided
                self._clients.append(genai.Client(api_key=""))
        
        with self._lock:
            client = self._clients[self._index]
            self._index = (self._index + 1) % len(self._clients)
        return client.aio


class Brain:
    def __init__(
        self,
        client: Any,
        model: str,
        thinking_level: str = "low",
        knowledge: KnowledgeBase | None = None,
        embed_model: str = "gemini-embedding-001",
        rag_top_k: int = 4,
    ) -> None:
        # `client` is a GeminiClient (shared with speech.py), or a fake in tests.
        self._client = client
        self.model = model
        self.thinking_level = thinking_level.strip().lower()
        self.knowledge = knowledge
        self.embed_model = embed_model
        self.rag_top_k = rag_top_k

    def _config(self, lang: str, voice: bool, context_text: str = "") -> types.GenerateContentConfig:
        parts = [SYSTEM_PROMPT, VOICE_RULES if voice else "", language_rule(lang)]
        if context_text:
            parts.append(f"<natural_farming_context>\n{context_text}\n</natural_farming_context>")
        instruction = "\n".join(p for p in parts if p)
        kwargs: dict[str, Any] = {"system_instruction": instruction}
        # No temperature / top_p / top_k: deprecated on newer Gemini models.
        if self.thinking_level and supports_thinking_level(self.model):
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=self.thinking_level)
        return types.GenerateContentConfig(**kwargs)

    async def _visual_search_query(self, image: tuple[bytes, str], caption: str) -> str:
        """Extract concise English agricultural search keywords from a photo for RAG lookup."""
        data, mime_type = image
        parts = [
            types.Part.from_bytes(data=data, mime_type=mime_type),
            types.Part.from_text(text=f"Caption: {caption}" if caption else "No caption."),
        ]
        cfg_kwargs: dict[str, Any] = {
            "system_instruction": IMAGE_TAG_PROMPT,
            "max_output_tokens": 64,
        }
        if self.thinking_level and supports_thinking_level(self.model):
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")

        async def do_tag(*a: Any, **kw: Any) -> Any:
            return await self._client.aio.models.generate_content(*a, **kw)

        try:
            resp = await with_retry(
                do_tag,
                retries=1,
                model=self.model,
                contents=[types.Content(role="user", parts=parts)],
                config=types.GenerateContentConfig(**cfg_kwargs),
                what="gemini vision tags",
            )
            tags = (resp.text or "").strip()
            return f"{caption} {tags}".strip()
        except Exception as exc:
            log.warning("vision keyword extraction failed, using caption fallback: %s", exc)
            return caption.strip() or "natural farming plant protection pest disease soil"

    async def _retrieve_context(self, query: str, image: tuple[bytes, str] | None) -> str:
        if self.knowledge is None or not self.knowledge.is_ready:
            return ""
        search_query = await self._visual_search_query(image, query) if image is not None else query
        chunks = await self.knowledge.search(
            search_query,
            client=self._client,
            embed_model=self.embed_model,
            top_k=self.rag_top_k,
        )
        return self.knowledge.format_context(chunks)

    async def answer(
        self,
        question: str,
        lang: str,
        history: list[dict[str, str]] | None = None,
        image: tuple[bytes, str] | None = None,
        voice: bool = False,
    ) -> str:
        """Ask Gemini. `history` is oldest-first [{"q": ..., "a": ...}];
        `image` is (bytes, mime_type)."""
        raw_question = question.strip()
        context_text = await self._retrieve_context(raw_question, image)

        contents: list[types.Content] = []
        for turn in history or []:
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=turn["q"])]))
            contents.append(types.Content(role="model", parts=[types.Part.from_text(text=turn["a"])]))

        parts: list[types.Part] = []
        if image is not None:
            data, mime_type = image
            parts.append(types.Part.from_bytes(data=data, mime_type=mime_type))
            question = raw_question or (
                "The farmer sent this photo without a question. Say what you see, "
                "the likely problem, how sure you are, and what natural farming step they can take."
            )
        parts.append(types.Part.from_text(text=question))
        contents.append(types.Content(role="user", parts=parts))

        async def do_call(*a: Any, **kw: Any) -> Any:
            return await self._client.aio.models.generate_content(*a, **kw)

        response = await with_retry(
            do_call,
            retries=max(2, getattr(self._client, "num_clients", 1) - 1),
            model=self.model,
            contents=contents,
            config=self._config(lang, voice, context_text),
            what="gemini",
        )
        text = (response.text or "").strip()
        if not text:
            raise BrainError("Gemini returned an empty answer (possibly blocked)")
        return text

    async def translate_for_voice(self, previous_answer: str, target_lang: str) -> str:
        """Re-express an existing answer in `target_lang` for voice delivery."""
        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            "Translate and adapt the following farming answer accurately for a spoken "
                            "voice note in the requested target language. Keep all facts and Natural "
                            "Farming advice identical:\n\n"
                            f"{previous_answer}"
                        )
                    )
                ],
            )
        ]

        async def do_call(*a: Any, **kw: Any) -> Any:
            return await self._client.aio.models.generate_content(*a, **kw)

        response = await with_retry(
            do_call,
            retries=max(2, getattr(self._client, "num_clients", 1) - 1),
            model=self.model,
            contents=contents,
            config=self._config(target_lang, voice=True),
            what="gemini translate",
        )
        text = (response.text or "").strip()
        if not text:
            raise BrainError("Gemini returned an empty translation")
        return text
