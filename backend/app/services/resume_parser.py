"""Local resume parsing and lightweight feature extraction.

Only PDF and plain-text resumes are supported, and everything runs locally with
``pypdf``/stdlib so the project stays zero-cost. The parser returns normalised
text; scoring lives in :mod:`app.services.scoring`.
"""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

from app.core.errors import ValidationAppError

MAX_RESUME_BYTES = 5 * 1024 * 1024
SUPPORTED_SUFFIXES = {".pdf", ".txt", ".text"}

# Canonical skill -> aliases found in resumes/job descriptions. Aliases are
# matched on word boundaries so "hr" does not match inside "through".
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "python": ("python",),
    "fastapi": ("fastapi",),
    "django": ("django",),
    "flask": ("flask",),
    "sql": ("sql", "postgresql", "postgres", "mysql", "sqlite"),
    "rest api": ("rest api", "restful", "rest"),
    "react": ("react", "react.js", "reactjs"),
    "javascript": ("javascript", "js"),
    "typescript": ("typescript", "ts"),
    "tailwind": ("tailwind", "tailwindcss"),
    "node.js": ("node.js", "nodejs", "node"),
    "html": ("html", "html5"),
    "css": ("css", "css3"),
    "data analysis": ("data analysis", "data analytics", "analytics"),
    "pandas": ("pandas",),
    "numpy": ("numpy",),
    "tableau": ("tableau",),
    "power bi": ("power bi", "powerbi"),
    "excel": ("excel", "spreadsheets"),
    "machine learning": ("machine learning", "ml"),
    "aws": ("aws", "amazon web services"),
    "docker": ("docker", "containers"),
    "kubernetes": ("kubernetes", "k8s"),
    "git": ("git", "github", "gitlab"),
    "communication": ("communication", "communicate", "stakeholder"),
    "recruitment": ("recruitment", "talent acquisition", "sourcing"),
    "payroll": ("payroll",),
    "accounting": ("accounting", "ledger", "reconciliation"),
    "sales": ("sales", "quota", "crm"),
    "negotiation": ("negotiation", "negotiating"),
    "operations": ("operations", "logistics", "facilities"),
    "human resources": ("human resources", "hr"),
    "leadership": ("leadership", "team lead", "managed a team"),
}

_EXPERIENCE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:relevant\s+|professional\s+)?experience",
    re.IGNORECASE,
)
_YEARS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", re.IGNORECASE)
_ACTION_VERBS = (
    "led",
    "built",
    "delivered",
    "managed",
    "achieved",
    "improved",
    "designed",
    "launched",
    "owned",
    "shipped",
)


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValidationAppError("Could not decode the resume text")


def _parse_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise ValidationAppError("PDF parsing is unavailable (pypdf not installed)") from exc

    try:
        reader = PdfReader(BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:  # noqa: BLE001 - surface a clean 422
        raise ValidationAppError("Could not read the PDF resume") from exc
    text = "\n".join(pages)
    if not text.strip():
        raise ValidationAppError(
            "The PDF contains no extractable text; upload a text-based PDF or TXT"
        )
    return text


def parse_resume_bytes(data: bytes, *, filename: str | None = None) -> str:
    """Extract normalised resume text from a PDF/TXT upload."""
    if not data:
        raise ValidationAppError("The resume file is empty")
    if len(data) > MAX_RESUME_BYTES:
        raise ValidationAppError("The resume file is too large (maximum 5 MB)")

    suffix = Path(filename or "").suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES and not data.startswith(b"%PDF"):
        raise ValidationAppError("Unsupported resume format; upload a PDF or TXT file")

    text = _parse_pdf(data) if (suffix == ".pdf" or data.startswith(b"%PDF")) else _decode_text(data)
    normalised = normalize_resume_text(text)
    if not normalised:
        raise ValidationAppError("The resume has no readable text")
    return normalised


def normalize_resume_text(text: str) -> str:
    """Collapse whitespace while keeping paragraph breaks readable."""
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    compact: list[str] = []
    for line in lines:
        if line:
            compact.append(line)
        elif compact and compact[-1] != "":
            compact.append("")
    return "\n".join(compact).strip()


def _alias_pattern(alias: str) -> re.Pattern[str]:
    escaped = re.escape(alias)
    return re.compile(rf"(?<![\w.]){escaped}(?![\w])", re.IGNORECASE)


_ALIAS_PATTERNS = {
    skill: tuple(_alias_pattern(alias) for alias in aliases)
    for skill, aliases in SKILL_ALIASES.items()
}


def extract_skills(text: str) -> list[str]:
    """Return canonical skills mentioned in ``text``, order-stable."""
    found: list[str] = []
    for skill, patterns in _ALIAS_PATTERNS.items():
        if any(pattern.search(text) for pattern in patterns):
            found.append(skill)
    return found


def extract_years_experience(text: str) -> float:
    """Estimate total years of experience from explicit statements."""
    explicit = [float(match.group(1)) for match in _EXPERIENCE_RE.finditer(text)]
    if explicit:
        return max(explicit)
    generic = [float(match.group(1)) for match in _YEARS_RE.finditer(text)]
    return max(generic) if generic else 0.0


def highest_education(text: str) -> str:
    """Return the highest education level mentioned in the resume."""
    lowered = text.lower()
    if any(word in lowered for word in ("phd", "ph.d", "doctorate")):
        return "doctorate"
    if any(word in lowered for word in ("master", "mba", "m.tech", "m.sc", "postgraduate")):
        return "master"
    if any(
        word in lowered
        for word in ("bachelor", "b.tech", "b.e.", "b.sc", "b.com", "undergraduate", "degree")
    ):
        return "bachelor"
    if "diploma" in lowered:
        return "diploma"
    return "unknown"


def count_action_verbs(text: str) -> int:
    lowered = text.lower()
    return sum(1 for verb in _ACTION_VERBS if re.search(rf"\b{verb}\b", lowered))
