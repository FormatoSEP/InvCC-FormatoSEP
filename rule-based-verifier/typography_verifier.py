"""Check font-family consistency in continuous prose."""

import re
from collections import Counter

from margin_verifier import body_text_lines
from models import Document, VerificationResult, Violation


def font_family(name: str) -> str:
    """Normalize subset prefixes and common bold/italic font variants."""

    name = name.split("+")[-1]
    if re.match(r"CM(?:R|BX|TI|SL|SS|B|S)\d", name, re.I):
        return "computer-modern"
    return re.sub(r"(?:bold|italic|oblique|regular|roman|psmt|mt|[\W\d_])+", "", name.casefold())


def verify_typography(document: Document, rule: dict) -> VerificationResult:
    """Compare font families on continuous prose, excluding heading styles."""

    counts = Counter()
    for page in document.pages:
        for line in body_text_lines(page):
            for name in set(font_family(font) for font in line.font_names):
                counts[name] += 1
    if sum(counts.values()) < rule["minimum_body_lines"]:
        return VerificationResult([], [Violation(None, "typography", "No hay suficiente texto corrido con datos tipográficos para verificar la uniformidad de la fuente")])
    family, count = counts.most_common(1)[0]
    if count / sum(counts.values()) < rule["minimum_family_ratio"]:
        return VerificationResult([Violation(None, "typography", f"El texto corrido usa familias tipográficas inconsistentes: {dict(sorted(counts.items()))}; la familia predominante es {family}")])
    return VerificationResult([])
