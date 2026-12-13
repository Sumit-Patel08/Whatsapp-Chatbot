"""Lightweight in-memory Natural Farming knowledge base with hybrid vector + keyword search.

Loads the pre-built JSON index (`app/data/nf_knowledge_index.json`) once at startup.
Uses pure-Python cosine similarity (~1-2 ms for ~75 chunks) plus cross-lingual
Gujarati/Hindi/Gujlish/English keyword matching so the bot consumes minimal tokens
without ever sending the full 53-page PDF on every request.
"""

from __future__ import annotations

import json
import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from google.genai import types

from app.retry import with_retry

log = logging.getLogger(__name__)

# Cross-lingual agricultural synonyms shared by offline indexing and runtime query expansion.
TERM_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bjeevamrit\b|\bjivamrut\b|\bjeevamrut\b|જીવામૃત|જીવામ્રુત|जीवामृत", re.I),
     "jeevamrit જીવામૃત જીવામ્રુત jeevamrut jivamrut जीवामृत"),
    (re.compile(r"\bghanjeevamrit\b|\bghanjivamrut\b|ઘનજીવામૃત|घनजीवामृत", re.I),
     "ghanjeevamrit ઘનજીવામૃત ghanjeevamrut ghanjivamrut घनजीवामृत"),
    (re.compile(r"\bbeejamrit\b|\bbijamrut\b|બીજામૃત|બીજામ્રુત|બીજ\s*માવજત|बीजामृत", re.I),
     "beejamrit બીજામૃત બીજામ્રુત beejamrut bijamrut बीजामृत seed treatment બીજ માવજત"),
    (re.compile(r"\bdasparni\b|\bdashparni\b|દશપર્ણી|दशपर्णी", re.I),
     "dasparni dashparni દશપર્ણી અર્ક dashparni ark दशपर्णी अर्क"),
    (re.compile(r"\bneemastra\b|\bnimastra\b|નીમાસ્ત્ર|નિમાસ્ત્ર|नीमास्त्र", re.I),
     "neemastra નીમાસ્ત્ર નિમાસ્ત્ર nimastra नीमास्त्र neem લીમડો"),
    (re.compile(r"\bbrahmastra\b|બ્રહ્માસ્ત્ર|ब्रह्मास्त्र", re.I),
     "brahmastra બ્રહ્માસ્ત્ર ब्रह्मास्त्र caterpillar"),
    (re.compile(r"\bagniastra\b|\bagneyastra\b|અગ્ન્યાસ્ત્ર|अग्न्यास्त्र", re.I),
     "agniastra અગ્ન્યાસ્ત્ર agneyastra अग्न्यास्त्र borer"),
    (re.compile(r"\bsaptadhanyaankur\b|સપ્તધાન્ય|सप्तधान्य", re.I),
     "saptadhanyaankur સપ્તધાન્યાંકુર અર્ક seven grain sprouts"),
    (re.compile(r"\bbuttermilk\b|\blassi\b|\bchh?aas\b|છાસ|છાશ|ખાટી\s*છાસ|छाछ|मट्ठा", re.I),
     "buttermilk sour buttermilk lassi ખાટી છાસ છાશ chhas chhaas छाछ मट्ठा fungicide"),
    (re.compile(r"\bcow\s*dung\b|\bgobar\b|\bchhan\b|છાણ|गोबर", re.I),
     "cow dung દેશી ગાયનું છાણ છાણ gobar chhan गोबर"),
    (re.compile(r"\bcow\s*urine\b|\bg[ao]umutra\b|ગૌમૂત્ર|ગૌમુત્ર|ગોમૂત્ર|गोमूत्र", re.I),
     "cow urine gomutra ગૌમૂત્ર ગૌમુત્ર gaumutra ગોમૂત્ર गोमूत्र"),
    (re.compile(r"\bneem\b|\blimbdo\b|લીમડ|नीम", re.I),
     "neem લીમડો લીમડાનાં પાન limbdo neem नीम"),
    (re.compile(r"\bturmeric\b|\bhaldar\b|\bhaldi\b|હળદર|हल्दी", re.I),
     "turmeric હળદર haldar हल्दी"),
    (re.compile(r"\bwood\s*ash\b|\bash\b|\brakh\b|રાખ|राख", re.I),
     "wood ash રાખ rakh राख"),
    (re.compile(r"\blime\b|\bchuno\b|\bchuna\b|ચૂનો|ચુનો|चूना", re.I),
     "lime ચૂનો chuno chuna चूना"),
    (re.compile(r"\bmulch|\bachhadan\b|આચ્છાદન|મલ્ચિંગ|मल्चिंग", re.I),
     "mulching residue mulch આચ્છાદન મલ્ચિંગ achhadan मल्चिंग"),
    (re.compile(r"\bweed|\bnindaman\b|\bkharpatwar\b|નિંદામણ|નિંદણ|खरपतवार", re.I),
     "weed management નિંદામણ નિંદણ nindaman kharpatwar खरपतवार"),
    (re.compile(r"\bwhitefl|\bsafed\s*makhi\b|સફેદ\s*માખી|सफेद\s*मक्खी", re.I),
     "whitefly whiteflies sucking pest સફેદ માખી safed makhi सफेद मक्खी"),
    (re.compile(r"\baphid|\bmolo\b|\bmashi\b|મોલો|મશી|माहू|चेपा", re.I),
     "aphids sucking pest મોલો મશી molo mashi माहू चेपा"),
    (re.compile(r"\bcaterpillar|\bbollworm|\bborer|\biyal\b|ઈયળ|ઇયળ|इल्ली|सुंडी", re.I),
     "caterpillar bollworm borer ઈયળ ઇયળ iyal इल्ली सुंडी"),
    (re.compile(r"\btermites?\b|\budhai\b|ઉધઈ|દીમક|दीमक", re.I),
     "termite termites ઉધઈ udhai दीमक"),
    (re.compile(r"\bfung|\bblight\b|\brot\b|\bwilt\b|\bfufund\b|ફૂગ|ફુગ|સુકારો|કોહવારો|कवक", re.I),
     "fungal fungicide blight rot damping off ફૂગ ફુગ રોગ સુકારો કોહવારો कवक"),
    (re.compile(r"\bintercrop|\bmixed\s*crop|\bdiversif|\bantarpak\b|આંતરપાક|મિશ્ર\s*પાક|सहफसल", re.I),
     "intercropping mixed cropping crop diversification આંતરપાક મિશ્ર પાક antarpak सहफसल"),
    (re.compile(r"\btrap\s*crop|\bpush.?pull\b|પિંજર\s*પાક", re.I),
     "trap crop push-pull પિંજર પાક"),
    (re.compile(r"\bseed|\bbij\b|\bbiyaran\b|બીજ|બિયારણ|बीज", re.I),
     "seed seeds treatment selection બીજ બિયારણ bij biyaran बीज"),
    (re.compile(r"\birrigat|\bdrip\b|\bwater\b|\bvapsa\b|\bpiyat\b|પિયત|ટપક|વાપ્સા|પાણી|सिंचाई", re.I),
     "irrigation drip micro-sprinkler vapsa water management પિયત પાણી ટપક વાપ્સા vapsa piyat सिंचाई"),
    (re.compile(r"\bearthworm|\balasiya\b|અળસિયા|केंचुआ", re.I),
     "earthworm earthworms અળસિયા alasiya केंचुआ"),
    (re.compile(r"\bsoil|\btillage\b|\bjamin\b|\bmati\b|જમીન|માટી|ખેડ|मिट्टी", re.I),
     "soil health zero tillage જમીન માટી ખેડ jamin mati khed मिट्टी"),
    (re.compile(r"\bcotton\b|\bkapaa?s\b|કપાસ|कपास", re.I),
     "cotton કપાસ kapaas kapas कपास"),
    (re.compile(r"\bgroundnut\b|\bmagfali\b|\bmoongfali\b|મગફળી|मूंगफली", re.I),
     "groundnut મગફળી magfali मूंगफली"),
]

_WORD_RE = re.compile(r"[\w\u0900-\u097f\u0a80-\u0aff]{2,}", re.UNICODE)


def extract_tags(text: str) -> str:
    """Return space-joined cross-lingual agricultural synonyms matching `text`."""
    tags: list[str] = []
    for pat, aliases in TERM_ALIASES:
        if pat.search(text):
            tags.append(aliases)
    return " ".join(tags)


def _tokenize(text: str) -> set[str]:
    return {tok.lower() for tok in _WORD_RE.findall(text)}


def _cosine(a: list[float], a_norm: float, b: list[float], b_norm: float) -> float:
    if a_norm == 0.0 or b_norm == 0.0 or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (a_norm * b_norm)


@dataclass
class KnowledgeChunk:
    id: str
    section: str
    title: str
    pages: str
    keywords: str
    text: str
    embedding: list[float]
    norm: float
    _search_tokens: set[str]
    _meta_tokens: set[str]


class KnowledgeBase:
    """In-memory Natural Farming chunk store supporting hybrid vector + keyword retrieval."""

    def __init__(self, chunks: list[KnowledgeChunk], dimensions: int = 768) -> None:
        self.chunks = chunks
        self.dimensions = dimensions

    @classmethod
    def from_raw_chunks(cls, raw_chunks: list[dict[str, Any]], dimensions: int = 768) -> KnowledgeBase:
        items: list[KnowledgeChunk] = []
        for raw in raw_chunks:
            emb = [float(x) for x in (raw.get("embedding") or [])]
            norm = math.sqrt(sum(x * x for x in emb)) if emb else 0.0
            section = str(raw.get("section") or "")
            title = str(raw.get("title") or "")
            keywords = str(raw.get("keywords") or "")
            text = str(raw.get("text") or "")
            items.append(
                KnowledgeChunk(
                    id=str(raw.get("id") or ""),
                    section=section,
                    title=title,
                    pages=str(raw.get("pages") or ""),
                    keywords=keywords,
                    text=text,
                    embedding=emb,
                    norm=norm,
                    _search_tokens=_tokenize(f"{section} {title} {keywords} {text}"),
                    _meta_tokens=_tokenize(f"{section} {title} {keywords}"),
                )
            )
        return cls(items, dimensions=dimensions)

    @classmethod
    def load(cls, path: str | Path) -> KnowledgeBase:
        index_path = Path(path)
        if not index_path.exists() and not index_path.is_absolute():
            candidate = Path(__file__).resolve().parent.parent / index_path
            if candidate.exists():
                index_path = candidate
        if not index_path.exists():
            log.warning("knowledge index not found at %s; running without RAG context", index_path)
            return cls([])
        data = json.loads(index_path.read_text(encoding="utf-8"))
        kb = cls.from_raw_chunks(
            data.get("chunks") or [],
            dimensions=int(data.get("dimensions") or 768),
        )
        log.info("loaded %d Natural Farming chunks from %s", len(kb.chunks), index_path)
        return kb

    @property
    def is_ready(self) -> bool:
        return bool(self.chunks)

    async def _embed_query(self, query: str, client: Any, embed_model: str) -> list[float] | None:
        if client is None or not any(c.embedding for c in self.chunks):
            return None

        async def do_embed(*a: Any, **kw: Any) -> Any:
            return await client.aio.models.embed_content(*a, **kw)

        try:
            resp = await with_retry(
                do_embed,
                retries=1,
                model=embed_model,
                contents=query,
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_QUERY",
                    output_dimensionality=self.dimensions,
                ),
                what="gemini embed",
            )
            embeddings = getattr(resp, "embeddings", None) or []
            if embeddings and getattr(embeddings[0], "values", None):
                return [float(x) for x in embeddings[0].values]
        except Exception as exc:
            log.warning("query embedding failed, falling back to keyword search: %s", exc)
        return None

    async def search(
        self,
        query: str,
        client: Any | None = None,
        embed_model: str = "gemini-embedding-001",
        top_k: int = 4,
    ) -> list[KnowledgeChunk]:
        if not self.chunks or not query.strip():
            return []

        expanded = f"{query} {extract_tags(query)}".strip()
        q_tokens = _tokenize(expanded)
        q_vec = await self._embed_query(expanded, client, embed_model)
        q_norm = math.sqrt(sum(x * x for x in q_vec)) if q_vec else 0.0

        scored: list[tuple[float, KnowledgeChunk]] = []
        for chunk in self.chunks:
            kw_overlap = len(q_tokens & chunk._search_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0
            meta_overlap = len(q_tokens & chunk._meta_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0
            kw_score = min(1.0, kw_overlap * 1.4 + meta_overlap * 0.8)

            if q_vec is not None and chunk.norm > 0.0:
                vec_score = max(0.0, _cosine(q_vec, q_norm, chunk.embedding, chunk.norm))
                score = 0.72 * vec_score + 0.28 * kw_score
            else:
                score = kw_score
            scored.append((score, chunk))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [chunk for _, chunk in scored[:top_k]]

    @staticmethod
    def format_context(chunks: list[KnowledgeChunk]) -> str:
        if not chunks:
            return ""
        blocks = []
        for idx, ch in enumerate(chunks, start=1):
            header = f"[{idx}] {ch.section} — {ch.title} (p.{ch.pages})"
            blocks.append(f"{header}\n{ch.text}")
        return "\n\n---\n\n".join(blocks)
