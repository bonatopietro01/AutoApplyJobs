"""Local, multilingual structured reading of a job posting (no API call).

The sheet is built once per posting revision and stored, so every regeneration
reuses it. It gives the writer and the reviewer an explicit checklist:
must-have vs nice-to-have requirements, responsibilities, languages, job ID and
special application instructions, in EN / IT / DE / FR postings.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SHEET_VERSION = 1

_SECTION_PATTERNS: dict[str, str] = {
    "nice_to_have": (
        r"nice[ -]to[ -]have|preferred|a plus|is a plus|desirable|would be (a )?plus|"
        r"gradit[oaie]|costituisce un plus|preferenziale|titolo preferenziale|"
        r"von vorteil|wünschenswert|idealerweise|ein plus|"
        r"un (plus|atout)|appréciée?s?|souhaitée?s?"
    ),
    "requirements": (
        r"requirements?|qualifications?|your profile|who you are|what you (bring|need|have)|"
        r"must have|skills|experience required|about you|we are looking for|you have|you bring|"
        r"requisiti|profilo|competenze|cerchiamo|richiesti|chi cerchiamo|"
        r"ihr profil|anforderungen|qualifikationen|das bringst du mit|was du mitbringst|wir erwarten|"
        r"profil recherché|votre profil|compétences|exigences|qualifications requises"
    ),
    "responsibilities": (
        r"responsibilit(y|ies)|what you('ll| will) do|your (role|tasks|mission)|the role|key tasks|duties|"
        r"mansioni|responsabilità|attività|di cosa ti occuperai|il ruolo|"
        r"ihre aufgaben|deine aufgaben|aufgaben|das erwartet dich|"
        r"missions?|vos missions|responsabilités|tâches"
    ),
    "offer": (
        r"what we offer|we offer|benefits|why join|offriamo|cosa offriamo|wir bieten|"
        r"unser angebot|nous offrons|ce que nous offrons"
    ),
    "about": (r"about (us|the company)|who we are|chi siamo|über uns|qui sommes-nous|à propos|"
              r"additional information|equal (employment )?opportunit|diversity|how to apply|application process|"
              r"ulteriori informazioni|informazioni aggiuntive|weitere informationen|kontakt|"
              r"informations complémentaires|disclaimer|legal notice"),
}
_LANGUAGES = {
    "English": r"\benglish\b|\binglese\b|\benglisch\b|\banglais\b",
    "Italian": r"\bitalian\b|\bitaliano\b|\bitalienisch\b|\bitalien\b",
    "German": r"\bgerman\b|\btedesco\b|\bdeutsch\b|\ballemand\b",
    "French": r"\bfrench\b|\bfrancese\b|\bfranzösisch\b|\bfrançais\b",
    "Spanish": r"\bspanish\b|\bspagnolo\b|\bspanisch\b|\bespagnol\b",
}
_INSTRUCTION_PATTERN = (
    r"(please (include|attach|send|submit|mention|upload)|cover letter (in|addressed)|"
    r"application (must|should) include|reference number|quote the|transcript|portfolio|"
    r"motivation letter|lettera di motivazione|allega|indicare|"
    r"bitte (senden|fügen|geben)|motivationsschreiben|zeugnisse|"
    r"merci de|lettre de motivation|joindre)"
)
_SENIORITY = (
    ("internship", r"\bintern(ship)?\b|\bstage\b|\btirocinio\b|\bpraktik(um|ant)\b|\bstagiaire\b"),
    ("graduate", r"\bgraduate\b|\bjunior\b|\bentry[- ]level\b|\bneolaureat|\bberufseinsteiger"),
    ("senior", r"\bsenior\b|\blead\b|\bprincipal\b|\bhead of\b"),
)


def _clean(line: str) -> str:
    return re.sub(r"^[\s\-•*·▪◦●–—\d.)]+", "", line).strip()


def _heading_kind(line: str) -> str | None:
    text = line.strip().rstrip(":").strip()
    if not text or len(text) > 70:
        return None
    lowered = text.casefold()
    for kind, pattern in _SECTION_PATTERNS.items():
        if re.search(pattern, lowered):
            return kind
    return None


def build_job_sheet(job: dict[str, Any]) -> dict[str, Any]:
    description = str(job.get("description") or "")
    lines = [line for line in re.split(r"\r?\n", description)]
    sections: dict[str, list[str]] = {key: [] for key in _SECTION_PATTERNS}
    current: str | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        kind = _heading_kind(line)
        if kind and (line.endswith(":") or len(line.split()) <= 6):
            current = kind
            remainder = line.split(":", 1)[1].strip() if ":" in line else ""
            if remainder:
                sections[kind].append(_clean(remainder))
            continue
        if current:
            cleaned = _clean(line)
            if 3 <= len(cleaned) <= 400:
                sections[current].append(cleaned)
    # Inline nice-to-have markers inside the requirements list.
    must, nice = [], list(sections["nice_to_have"])
    for item in sections["requirements"]:
        (nice if re.search(_SECTION_PATTERNS["nice_to_have"], item.casefold()) else must).append(item)
    text = description.casefold()
    title = str(job.get("title") or "")
    languages = [name for name, pattern in _LANGUAGES.items() if re.search(pattern, text)]
    job_id_match = re.search(r"(?:job|requisition|req|reference|ref|stellen|annuncio)[ .\-_]*(?:id|no\.?|number|nr\.?|#)\s*[:#]?\s*([A-Z0-9][A-Z0-9\-_/]{2,24})",
                             description, re.IGNORECASE)
    instructions = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n", description):
        if re.search(_INSTRUCTION_PATTERN, sentence.casefold()) and 10 <= len(sentence.strip()) <= 300:
            instructions.append(sentence.strip())
    seniority = next((label for label, pattern in _SENIORITY if re.search(pattern, (title + " " + text[:1500]).casefold())), "")
    found_structure = bool(must or nice or sections["responsibilities"])
    return {
        "version": SHEET_VERSION,
        "structured": found_structure,
        "responsibilities": sections["responsibilities"][:12],
        "must_have": must[:12],
        "nice_to_have": nice[:8],
        "languages_mentioned": languages,
        "seniority": seniority,
        "job_reference": job_id_match.group(1) if job_id_match else "",
        "application_instructions": instructions[:5],
    }


def sheet_hash(job: dict[str, Any]) -> str:
    material = json.dumps([SHEET_VERSION, job.get("title"), job.get("description")], ensure_ascii=False)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def sheet_as_text(sheet: dict[str, Any]) -> str:
    """Compact text for role_analysis when no research agent produced one."""
    parts = []
    for label, key in (("Responsabilità", "responsibilities"), ("Requisiti obbligatori", "must_have"),
                       ("Requisiti preferenziali", "nice_to_have")):
        if sheet.get(key):
            parts.append(label + ":\n" + "\n".join(f"- {item}" for item in sheet[key]))
    extras = []
    if sheet.get("languages_mentioned"):
        extras.append("Lingue citate: " + ", ".join(sheet["languages_mentioned"]))
    if sheet.get("seniority"):
        extras.append("Seniority: " + sheet["seniority"])
    if sheet.get("job_reference"):
        extras.append("Riferimento annuncio: " + sheet["job_reference"])
    if sheet.get("application_instructions"):
        extras.append("Istruzioni di candidatura: " + " | ".join(sheet["application_instructions"]))
    if extras:
        parts.append("\n".join(extras))
    return "\n\n".join(parts)
