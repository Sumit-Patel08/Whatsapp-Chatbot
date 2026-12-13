"""Offline ingestion script: parse Natural Farming PDF -> structured chunks -> Gemini embeddings.

Usage:
    python -m scripts.ingest_context
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF (offline ingestion only)
from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.knowledge import extract_tags

PDF_PATH = Path("Context/GujaratNaturalFarmingScienceUniversityGujarat.pdf")
OUT_PATH = Path("app/data/nf_knowledge_index.json")
EMBED_MODEL = "gemini-embedding-001"
EMBED_DIMS = 768
MAX_CHUNK_CHARS = 2200

# Top-level section headings in the GNFSU Natural Farming PDF.
MAJOR_SECTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^A\.\s*Soil health management practices", re.I), "Soil Health Management"),
    (re.compile(r"^B\.\s*Nutrient management practices", re.I), "Nutrient Management"),
    (re.compile(r"^A\.\s*Plant protection practices", re.I), "Plant Protection"),
    (re.compile(r"^D\.\s*Weed Management in Natural Farming", re.I), "Weed Management"),
    (re.compile(r"^E\.\s*Seed Selection, Treatment and sowing practices", re.I), "Seed Selection & Sowing"),
    (re.compile(r"^F\.\s*Seed Treatment Practice", re.I), "Seed Treatment"),
    (re.compile(r"^A\.\s*Cropping system practices", re.I), "Cropping Systems"),
    (re.compile(r"^Water management in natural farming", re.I), "Water Management & VAPSA"),
]

# Sub-heading patterns where starting a new chunk preserves complete recipes / protocols.
SUBHEADING_PATTERNS = [
    re.compile(r"^(?:ii|iii|iv|II|III|IV)\.\s+"),
    re.compile(r"^\(?(?:ii|iii|iv)\)?\s+(?:Name|Brief|Benefits|Protocols?)"),
    re.compile(r"^(?:Protocol|Brief description|Benefits of the practices)\s*:?", re.I),
    re.compile(r"^(?:\d+\.)\s*Preparation of\s+", re.I),
    re.compile(r"^(?:Preparation of|Soil Application of|Spraying (?:of )?Jeevamrit|Saptadhanyaankur ark Usage|Pre-season Dry Sowing|Principles of VAPSA|Water Management Techniques)", re.I),
    re.compile(r"^For crops with a duration of\s+", re.I),
    re.compile(r"^[A-B]\)\s*(?:Parallel|Sequential)\s+", re.I),
]


def _extract_pages(pdf_path: Path) -> list[tuple[int, str]]:
    doc = fitz.open(pdf_path)
    pages: list[tuple[int, str]] = []
    for idx, page in enumerate(doc, start=1):
        if idx == 1:
            continue  # Skip cover page
        raw = page.get_text("text")
        lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines()]
        cleaned = "\n".join(ln for ln in lines if ln)
        if cleaned:
            pages.append((idx, cleaned))
    return pages


def _detect_major_section(line: str) -> str | None:
    for pat, label in MAJOR_SECTION_PATTERNS:
        if pat.match(line):
            return label
    return None


def _is_subheading(line: str) -> bool:
    return any(pat.match(line) for pat in SUBHEADING_PATTERNS)


def _split_oversized(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    lines = text.splitlines()
    parts: list[str] = []
    buf: list[str] = []
    buf_len = 0
    for ln in lines:
        # Prefer breaking at numbered item boundaries when buffer is getting full
        is_item_start = bool(re.match(r"^(?:\d+[\.\)]|[a-g]\.|•)\s+", ln))
        if buf and ((buf_len + len(ln) + 1 > max_chars) or (is_item_start and buf_len > max_chars * 0.65)):
            parts.append("\n".join(buf).strip())
            buf = [ln]
            buf_len = len(ln)
        else:
            buf.append(ln)
            buf_len += len(ln) + 1
    if buf:
        parts.append("\n".join(buf).strip())
    return [p for p in parts if p]


def build_chunks(pdf_path: Path = PDF_PATH) -> list[dict[str, Any]]:
    pages = _extract_pages(pdf_path)
    sections: list[dict[str, Any]] = []
    current_section = "Natural Farming Package of Practices"
    current_title = "Overview"
    buf_lines: list[str] = []
    buf_pages: list[int] = []

    def flush() -> None:
        nonlocal buf_lines, buf_pages
        body = "\n".join(buf_lines).strip()
        if not body or len(body) < 40:
            buf_lines = []
            buf_pages = []
            return
        p_start, p_end = min(buf_pages), max(buf_pages)
        page_range = str(p_start) if p_start == p_end else f"{p_start}-{p_end}"
        for idx, piece in enumerate(_split_oversized(body)):
            suffix = f" (Part {idx + 1})" if idx > 0 else ""
            sections.append(
                {
                    "section": current_section,
                    "title": f"{current_title}{suffix}",
                    "pages": page_range,
                    "text": piece,
                }
            )
        buf_lines = []
        buf_pages = []

    for page_num, page_text in pages:
        for line in page_text.splitlines():
            major = _detect_major_section(line)
            if major:
                flush()
                current_section = major
                current_title = line
                buf_lines.append(line)
                buf_pages.append(page_num)
                continue

            is_recipe_heading = bool(re.match(r"^(?:\d+\.\s*)?Preparation of\s+", line, re.I))
            if (is_recipe_heading and len("\n".join(buf_lines)) >= 120) or (
                _is_subheading(line) and len("\n".join(buf_lines)) >= 350
            ):
                flush()
                current_title = line[:100]

            buf_lines.append(line)
            buf_pages.append(page_num)

    flush()

    # Merge tiny trailing fragments (< 250 chars) into adjacent chunk of same section
    merged: list[dict[str, Any]] = []
    for chunk in sections:
        if (
            merged
            and len(chunk["text"]) < 250
            and merged[-1]["section"] == chunk["section"]
            and len(merged[-1]["text"]) + len(chunk["text"]) < MAX_CHUNK_CHARS
        ):
            merged[-1]["text"] += "\n" + chunk["text"]
            p0 = merged[-1]["pages"].split("-")[0]
            p1 = chunk["pages"].split("-")[-1]
            merged[-1]["pages"] = p0 if p0 == p1 else f"{p0}-{p1}"
        else:
            merged.append(chunk)

    for i, chunk in enumerate(merged, start=1):
        chunk["id"] = f"nf-{i:03d}"
        chunk["keywords"] = extract_tags(f"{chunk['section']} {chunk['title']} {chunk['text']}")
    return merged


def _embed_chunks(chunks: list[dict[str, Any]], api_key: str) -> None:
    client = genai.Client(api_key=api_key)
    batch_size = 10
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        texts = [
            f"Section: {c['section']}\nTopic: {c['title']}\nTags: {c['keywords']}\n\n{c['text']}"
            for c in batch
        ]
        while True:
            try:
                resp = client.models.embed_content(
                    model=EMBED_MODEL,
                    contents=texts,
                    config=types.EmbedContentConfig(
                        task_type="RETRIEVAL_DOCUMENT",
                        output_dimensionality=EMBED_DIMS,
                    ),
                )
                break
            except genai_errors.ClientError as exc:
                if getattr(exc, "code", None) == 429:
                    print(f"Rate limited at chunk {start + 1}; sleeping 20s...")
                    time.sleep(20)
                    continue
                raise
        for chunk, emb in zip(batch, resp.embeddings):
            chunk["embedding"] = [round(float(x), 6) for x in emb.values]
        print(f"Embedded {min(start + batch_size, len(chunks))}/{len(chunks)} chunks")
        if start + batch_size < len(chunks):
            time.sleep(10)


def main() -> int:
    load_dotenv()
    raw_keys = os.getenv("GEMINI_API_KEY", "")
    api_key = next((k.strip() for k in raw_keys.split(",") if k.strip()), "")
    if not api_key:
        print("ERROR: GEMINI_API_KEY is not set in .env or environment.", file=sys.stderr)
        return 1
    if not PDF_PATH.exists():
        print(f"ERROR: Missing PDF at {PDF_PATH}", file=sys.stderr)
        return 1

    chunks = build_chunks(PDF_PATH)
    print(f"Built {len(chunks)} chunks from {PDF_PATH}")
    _embed_chunks(chunks, api_key)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": PDF_PATH.as_posix(),
        "embed_model": EMBED_MODEL,
        "dimensions": EMBED_DIMS,
        "chunks": chunks,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    size_kb = OUT_PATH.stat().st_size / 1024.0
    print(f"Wrote {OUT_PATH} ({size_kb:.1f} KB, {len(chunks)} chunks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
