"""Readable download names for cover-letter files.

Format: ``<Position-Abbreviated>_CoverLetter_<FirstLast>_<MMYY>[_vN].<ext>``,
for example ``MES-Automation-Engineer_CoverLetter_PietroBonato_1126.pdf``.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

MAX_POSITION_WORDS = 5
MAX_POSITION_CHARS = 40
FALLBACK_POSITION = "Position"
FALLBACK_CANDIDATE = "Candidate"
# Words that add length but no meaning to a short position label.
_FILLER_WORDS = frozenset({
    "a", "an", "the", "of", "and", "for", "in", "with", "to", "at", "on", "by", "within",
    "di", "e", "per", "con", "del", "della", "de", "la", "le", "et", "en", "und", "fur", "im", "der",
})

# Workload, gender and contract markers that add noise to a file name.
_NOISE_PATTERNS = (
    r"\([^)]*\)",                       # (m/f/d), (BE-CSS-...), (80%), (contract)
    r"\[[^\]]*\]",
    r"\b\d{1,3}\s*(?:[-–]\s*\d{1,3}\s*)?%",  # 80-100 %, 60%
    r"\b[mfwdx]\s*/\s*[mfwdx](?:\s*/\s*[mfwdx])?\b",  # m/f/d without brackets
)


def _ascii_words(value: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.findall(r"[A-Za-z0-9]+(?:\+\+|#)?", ascii_text)


def abbreviate_position(title: str) -> str:
    """Return a short, file-safe position label joined with dashes."""
    text = str(title or "")
    for pattern in _NOISE_PATTERNS:
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    words = [word.replace("+", "p").replace("#", "sharp") for word in _ascii_words(text)
             if word.casefold() not in _FILLER_WORDS]
    label_words: list[str] = []
    for word in words[:MAX_POSITION_WORDS]:
        candidate = "-".join([*label_words, word])
        if len(candidate) > MAX_POSITION_CHARS and label_words:
            break
        label_words.append(word)
    label = "-".join(label_words)[:MAX_POSITION_CHARS].strip("-")
    return label or FALLBACK_POSITION


def candidate_token(name: str) -> str:
    """Join the candidate's name parts without spaces or accents (Pietro Bonato -> PietroBonato)."""
    parts = _ascii_words(str(name or ""))
    token = "".join(part[:1].upper() + part[1:] for part in parts)
    return token or FALLBACK_CANDIDATE


def candidate_name_from_context(context_path: Path) -> str:
    """Read the name from the first heading of CANDIDATE_CONTEXT.md ("# Candidate Context - Name")."""
    try:
        with context_path.open(encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                match = re.match(r"^#\s*Candidate Context\s*[-–:]\s*(.+)$", stripped, flags=re.IGNORECASE)
                return match.group(1).strip() if match else ""
    except OSError:
        return ""
    return ""


def month_year_token(created_at: str | None) -> str:
    """Return MMYY for an ISO timestamp, falling back to the current month."""
    moment: datetime | None = None
    if created_at:
        try:
            moment = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
        except ValueError:
            moment = None
    if moment is None:
        moment = datetime.now(timezone.utc)
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return f"{moment.month:02d}{moment.year % 100:02d}"


def cover_letter_basename(title: str, candidate_name: str, created_at: str | None, sequence: int = 1) -> str:
    """Base name without extension; ``sequence`` > 1 adds ``_vN`` for repeated months."""
    base = f"{abbreviate_position(title)}_CoverLetter_{candidate_token(candidate_name)}_{month_year_token(created_at)}"
    return f"{base}_v{sequence}" if sequence > 1 else base


def assign_download_filenames(title: str, candidate_name: str, letters: Iterable[Mapping[str, object]]) -> dict[int, str]:
    """Map each letter id to its download name, numbering versions created in the same month."""
    ordered = sorted(
        (letter for letter in letters if letter.get("id") is not None),
        key=lambda letter: (int(letter.get("version") or 0), int(letter.get("id") or 0)),
    )
    seen: dict[tuple[str, str], int] = {}
    names: dict[int, str] = {}
    for letter in ordered:
        file_format = str(letter.get("file_format") or "pdf").lower()
        month = month_year_token(str(letter.get("created_at") or ""))
        key = (file_format, month)
        seen[key] = seen.get(key, 0) + 1
        names[int(letter["id"])] = (
            cover_letter_basename(title, candidate_name, str(letter.get("created_at") or ""), seen[key])
            + "." + file_format
        )
    return names
