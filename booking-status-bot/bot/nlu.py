"""Understanding free-text messages.

Order of decisions:
1. a booking reference anywhere in the message  -> look it up
2. keywords from config/intents.yaml (typo tolerant) -> intent reply
3. something that looks like a mistyped reference -> polite "that doesn't look like a reference"
4. optional AI fallback (LLM_FALLBACK=true) -> intent / reference only, never free-form answers
5. otherwise a short help message
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal, Protocol

from .service import ReferenceParser

_WORDS = re.compile(r"[\w']+")
_CANDIDATE = re.compile(r"#?[A-Za-z0-9][A-Za-z0-9-]{2,}")


@dataclass(frozen=True, slots=True)
class Intent:
    name: str
    keywords: tuple[str, ...]
    reply: str
    buttons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Understanding:
    kind: Literal["lookup", "intent", "invalid", "unknown"]
    reference: str | None = None
    intent: Intent | None = None
    text: str = ""
    via: str = "rules"


class Classifier(Protocol):
    async def classify(self, text: str) -> tuple[str | None, str | None] | None:
        """Return (intent name, reference) or None when unsure / unavailable."""


def fold(text: str) -> str:
    """lower-case and strip accents so 'Réservation' matches 'reservation'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


class IntentEngine:
    PRIORITY = ("support", "help")  # these win even when the message also contains a mistyped reference

    def __init__(self, intents: list[Intent], parser: ReferenceParser, *, fuzzy: float = 0.84,
                 classifier: Classifier | None = None):
        self.intents = intents
        self.by_name = {i.name: i for i in intents}
        self.parser = parser
        self.fuzzy = fuzzy
        self.classifier = classifier
        self._phrases = [(i, tuple(_WORDS.findall(fold(k)))) for i in intents for k in i.keywords]

    @classmethod
    def from_config(cls, data: dict[str, Any], parser: ReferenceParser, classifier: Classifier | None = None) -> IntentEngine:
        intents = [
            Intent(name=str(name), keywords=tuple(str(k) for k in spec.get("keywords", [])),
                   reply=str(spec.get("reply", name)), buttons=tuple(spec.get("buttons", [])))
            for name, spec in (data.get("intents") or {}).items()
        ]
        return cls(intents, parser, fuzzy=float(data.get("fuzzy_match", 0.84)), classifier=classifier)

    async def understand(self, text: str) -> Understanding:
        refs = self.parser.extract(text)
        if refs:
            return Understanding("lookup", reference=refs[0], text=text)

        intent, via = self.match(text)
        candidate = next((c for c in _CANDIDATE.findall(text) if sum(ch.isdigit() for ch in c) >= 2), None)
        if intent and (intent.name in self.PRIORITY or not candidate):
            return Understanding("intent", intent=intent, text=text, via=via)
        if candidate:
            return Understanding("invalid", text=candidate.lstrip("#"))

        if self.classifier is not None:
            verdict = await self.classifier.classify(text)
            if verdict:
                name, reference = verdict
                variants = (reference, re.sub(r"\s+", "-", reference), re.sub(r"\s+", "", reference)) if reference else ()
                ref = next((r for r in map(self.parser.normalize, variants) if r), None)
                if ref:
                    return Understanding("lookup", reference=ref, text=text, via="ai")
                if name in self.by_name:
                    return Understanding("intent", intent=self.by_name[name], text=text, via="ai")
        return Understanding("unknown", text=text)

    def match(self, text: str) -> tuple[Intent | None, str]:
        words = _WORDS.findall(fold(text))
        best: tuple[int, Intent | None, str] = (0, None, "rules")
        for intent, phrase in self._phrases:
            if not phrase:
                continue
            n = len(phrase)
            if any(tuple(words[i:i + n]) == phrase for i in range(len(words) - n + 1)):
                score, via = 2 * n, "rules"
            elif n == 1 and len(phrase[0]) >= 4 and any(
                    len(w) >= 4 and SequenceMatcher(None, w, phrase[0]).ratio() >= self.fuzzy for w in words):
                score, via = 1, "fuzzy"  # tolerate typos such as "suport" or "hepl"
            else:
                continue
            if score > best[0]:
                best = (score, intent, via)
        return best[1], best[2]
