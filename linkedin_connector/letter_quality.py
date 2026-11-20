"""Deterministic, local quality checks for generated cover letters.

No network, no model: these rules catch the patterns observed in real output
(formulaic openings, AI-sounding words, unfilled placeholders) so the pipeline
can fix them once and flag the letter only for problems that really need a human.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

# (label, regex). Labels are what the user and the revision prompt see.
STYLE_PATTERNS: tuple[tuple[str, str], ...] = (
    ("I am writing to express", r"\bI am writing to (express|apply|submit)\b"),
    ("eager", r"\beager(ly)?\b"),
    ("excited", r"\bexcit(ed|ing|ement)\b"),
    ("thrilled", r"\bthrilled\b"),
    ("passion", r"\bpassion(ate|ately)?\b"),
    ("leverage", r"\bleverag(e|es|ed|ing)\b"),
    ("aligns perfectly", r"\balign(s|ed)? (perfectly|seamlessly|closely|well) with\b"),
    ("honed", r"\bhon(ed|ing)\b"),
    ("transformative", r"\btransformative\b"),
    ("delve", r"\bdelv(e|es|ing)\b"),
    ("seamless", r"\bseamless(ly)?\b"),
    ("cutting-edge", r"\bcutting[- ]edge\b"),
    ("spearheaded", r"\bspearhead(ed|ing)?\b"),
    ("uniquely positioned", r"\buniquely positioned\b"),
    ("testament", r"\btestament\b"),
    ("pivotal", r"\bpivotal\b"),
    ("multifaceted", r"\bmultifaceted\b"),
    ("dynamic landscape", r"\bdynamic (landscape|environment)\b"),
    ("harness", r"\bharness(ed|ing)?\b"),
    ("underscore", r"\bunderscor(e|es|ed|ing)\b"),
)
PLACEHOLDER_PATTERN = r"\[[^\[\]\n]{1,40}\]"
DATE_PLACEHOLDER_PATTERN = r"\[(date|data|today'?s date|current date)\]"
MAX_WORDS = 480


def today_label(today: date | None = None) -> str:
    today = today or date.today()
    return f"{today.day} {today.strftime('%B')} {today.year}"


def fill_date(text: str, today: date | None = None) -> str:
    """Replace a date placeholder with today's date (e.g. '18 November 2026')."""
    return re.sub(DATE_PLACEHOLDER_PATTERN, today_label(today), text or "", flags=re.IGNORECASE)


def _body(text: str) -> str:
    """Letter body from the salutation on, so header lines do not skew counts."""
    match = re.search(r"^\s*Dear\b", text or "", flags=re.IGNORECASE | re.MULTILINE)
    return text[match.start():] if match else (text or "")


def analyze(text: str) -> dict[str, Any]:
    """Return a structured quality report. 'blocking' issues require human review."""
    text = text or ""
    style_issues = []
    for label, pattern in STYLE_PATTERNS:
        count = len(re.findall(pattern, text, flags=re.IGNORECASE))
        if count:
            style_issues.append({"phrase": label, "count": count})
    placeholders = sorted(set(re.findall(PLACEHOLDER_PATTERN, text)))
    body = _body(text)
    paragraphs = [part for part in re.split(r"\n\s*\n", body.strip()) if part.strip()]
    words = len(re.findall(r"\b\w+\b", body))
    blocking: list[str] = []
    warnings: list[str] = []
    if not text.strip():
        blocking.append("Lettera vuota.")
    if placeholders:
        blocking.append("Segnaposto non compilati: " + ", ".join(placeholders))
    if style_issues:
        warnings.append("Formule da evitare: " + ", ".join(item["phrase"] for item in style_issues))
    if words > MAX_WORDS:
        warnings.append(f"Lettera lunga: {words} parole (obiettivo ≤ {MAX_WORDS}).")
    return {
        "style_issues": style_issues,
        "style_issue_count": sum(item["count"] for item in style_issues),
        "placeholders": placeholders,
        "word_count": words,
        "paragraph_count": len(paragraphs),
        "blocking": blocking,
        "warnings": warnings,
    }


def revision_comment(report: dict[str, Any]) -> str:
    """Targeted instruction for one automatic rewrite of only the flagged wording."""
    phrases = ", ".join(f'"{item["phrase"]}"' for item in report.get("style_issues", []))
    parts = [
        "Revisione automatica di stile. Riscrivi solo le frasi che contengono queste formule: "
        f"{phrases}. Usa un inglese semplice, diretto e professionale.",
        "Non aprire con 'I am writing to express/apply'. Inizia con il ruolo e la prova più forte.",
        "Non cambiare fatti, esperienze, struttura o lunghezza; non aggiungere nulla. "
        "Non inserire segnaposto tra parentesi quadre.",
    ]
    if report.get("word_count", 0) > MAX_WORDS:
        parts.append(f"Accorcia a circa {MAX_WORDS - 80} parole eliminando ripetizioni.")
    parts.append("Imposta learning_generalizable=false.")
    return " ".join(parts)


def looks_like_cover_letter(text: str) -> tuple[bool, str]:
    """Heuristic check used before saving a style example."""
    text = (text or "").strip()
    words = len(re.findall(r"\b\w+\b", text))
    if words < 120:
        return False, f"Il testo ha solo {words} parole: non sembra una cover letter completa."
    if words > 1_200:
        return False, f"Il testo ha {words} parole: sembra un documento diverso da una cover letter."
    has_greeting = re.search(r"\b(dear|gentile|spettabile|egregio|to whom|hello|hi)\b", text, re.IGNORECASE)
    has_closing = re.search(r"\b(regards|sincerely|best|cordiali saluti|distinti saluti|thank you|grazie)\b",
                            text, re.IGNORECASE)
    first_person = len(re.findall(r"\b(I|my|me|io|mi|mio|mia)\b", text))
    if not (has_greeting or has_closing) or first_person < 5:
        return False, "Il testo non sembra una lettera (manca saluto/chiusura o prima persona)."
    return True, ""
