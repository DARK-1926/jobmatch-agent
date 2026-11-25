"""Turn job HTML into plain text using the stdlib parser (never executes anything)."""
import re
from html import unescape
from html.parser import HTMLParser

BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section"}
SKIP_TAGS = {"script", "style"}


class _Stripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:  # type: ignore[type-arg]
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _Stripper()
    p.feed(html or "")
    text = unescape("".join(p.parts))
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def normalize_ws(text: str) -> str:
    """Used for hashing and for verbatim quote checks."""
    return re.sub(r"\s+", " ", text or "").strip().lower()


SENIORITY_WORDS = [
    ("intern", ("intern", "praktikum", "praktikant", "werkstudent", "working student")),
    ("junior", ("junior", "entry", "graduate", "trainee")),
    ("lead", ("lead", "principal", "head of", "director", "staff")),
    ("senior", ("senior", "sr.", "sr ")),
]


def guess_seniority(title: str, level_hint: str = "") -> str | None:
    t = f"{title} {level_hint}".lower()
    for label, words in SENIORITY_WORDS:
        if any(w in t for w in words):
            return label
    return "mid" if level_hint.lower() in ("midweight", "mid", "middle") else None
