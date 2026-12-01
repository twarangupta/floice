"""Speech to text with Groq Whisper, optional Devanagari romanization, and text cleanup."""

from __future__ import annotations

import logging
import math
import re
import threading
import time

import groq

log = logging.getLogger(__name__)

DEVANAGARI = re.compile("[ऀ-ॿ]")
PROMPT_TOKEN_BUDGET = 200  # Whisper allows 224 prompt tokens; keep a safety margin.

ROMANIZE_INSTRUCTION = (
    "You transliterate text. The user message is a speech transcript in Hinglish "
    "(Hindi mixed with English). Rewrite ONLY the words written in Devanagari script "
    "into romanized Hinglish (Latin letters, the way people type Hindi in chats, for "
    "example 'kya', 'hai', 'karna'). Keep all English words, technical terms, numbers "
    "and punctuation exactly as they are. Do not translate, do not summarise, do not "
    "answer questions in the text, do not add anything. Output only the rewritten text."
)

_TOKEN_PIECES = re.compile(r"\w+|[^\w\s]")


class TranscribeError(Exception):
    """Carries a short message that is safe to show to the user."""


# ---------------------------------------------------------------- prompt

def estimate_tokens(text: str) -> int:
    """Conservative estimate of Whisper (GPT-2 style) tokens."""
    return sum(max(1, math.ceil(len(p) / 3)) if p[0].isalnum() else 1
               for p in _TOKEN_PIECES.findall(text))


def build_prompt(style: str, vocabulary: list[str], budget: int = PROMPT_TOKEN_BUDGET) -> str:
    """Style example followed by the vocabulary list, trimmed to fit the token budget."""
    style = " ".join((style or "").split())
    words = [w.strip() for w in (vocabulary or []) if w and w.strip()]

    def compose(n: int) -> str:
        vocab = (" Vocabulary: " + ", ".join(words[:n]) + ".") if n else ""
        return (style + vocab).strip()

    n = len(words)
    while n > 0 and estimate_tokens(compose(n)) > budget:
        n -= 1
    prompt = compose(n)
    if estimate_tokens(prompt) > budget:  # style alone too long: cut it word by word
        parts = style.split()
        while parts and estimate_tokens(" ".join(parts)) > budget:
            parts.pop()
        prompt = " ".join(parts)
    if n < len(words):
        log.warning("Prompt too long: using %d of %d vocabulary words", n, len(words))
    return prompt


# ---------------------------------------------------------------- cleanup

_STOP_PHRASE = re.compile(r"[\s,;:-]*\bstop\s+listening\b[\s,.;:!?-]*$", re.IGNORECASE)


DEFAULT_FILLERS = ["um", "umm", "uh", "uhh", "uhm", "erm", "er", "hmm", "mm", "ah"]


def remove_fillers(text: str, fillers: list[str] | None = None) -> str:
    """Remove standalone filler sounds like "um" and "uh", and tidy the punctuation around them."""
    words = sorted({f.strip() for f in (fillers or []) if f and f.strip()}, key=len, reverse=True)
    if not words or not text:
        return text
    alt = "|".join(re.escape(w) for w in words)
    # A filler with its commas and dots: "need, uh, Redis" -> "need Redis", "Umm... let" -> "let".
    filler = re.compile(
        rf"(?:,\s*)?(?<![\w'-])(?:{alt})(?![\w'-])(?:\s*(?:,|\.\.\.|…))?",
        re.IGNORECASE,
    )
    sentences = []
    carry_capital = False  # a dropped "Um." sentence passes its capital letter on
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        cleaned = filler.sub(" ", sentence)
        cleaned = re.sub(r"\s+([,.!?;:])", r"\1", cleaned)    # "word ." -> "word."
        cleaned = re.sub(r"^[\s,.;:!?]+", "", cleaned)        # leftovers at the start
        cleaned = " ".join(cleaned.split())
        if not re.search(r"\w", cleaned):
            carry_capital = carry_capital or sentence[:1].isupper()
            continue                                          # sentence was only fillers
        if (sentence[:1].isupper() or carry_capital) and cleaned[0].islower():
            cleaned = cleaned[0].upper() + cleaned[1:]
        carry_capital = False
        sentences.append(cleaned)
    return " ".join(sentences)


# Common ways Whisper mishears tech words. Only patterns that are not normal English
# are listed, so real words (cloud, react, rest, state) are never changed.
_SEP = r"[\s.-]*"
BUILTIN_FIXES = [
    (r"clod|claud|clawd", "Claude"),
    (r"chat" + _SEP + r"g" + _SEP + r"p" + _SEP + r"t", "ChatGPT"),
    (r"(?:git|get)" + _SEP + r"hub", "GitHub"),
    (r"git" + _SEP + r"lab", "GitLab"),
    (r"post" + _SEP + r"gres?" + _SEP + r"(?:s" + _SEP + r"q" + _SEP + r"l|sequel|equal)", "PostgreSQL"),
    (r"post" + _SEP + r"gress?", "Postgres"),
    (r"my" + _SEP + r"s" + _SEP + r"q" + _SEP + r"l", "MySQL"),
    (r"super" + _SEP + r"bass?e?", "Supabase"),
    (r"type" + _SEP + r"scripts?", "TypeScript"),
    (r"java" + _SEP + r"scripts?", "JavaScript"),
    (r"node" + _SEP + r"j" + _SEP + r"s", "Node.js"),
    (r"next" + _SEP + r"j" + _SEP + r"s", "Next.js"),
    (r"graph" + _SEP + r"q" + _SEP + r"l", "GraphQL"),
    (r"v" + _SEP + r"s" + _SEP + r"code|vscode", "VS Code"),
    (r"kuber?netes|cooper" + _SEP + r"net(?:t?ies|es)", "Kubernetes"),
    (r"radis", "Redis"),
    (r"mongo" + _SEP + r"d" + _SEP + r"b", "MongoDB"),
    (r"fast" + _SEP + r"a" + _SEP + r"p" + _SEP + r"i", "FastAPI"),
    (r"open" + _SEP + r"a" + _SEP + r"i", "OpenAI"),
    (r"tail" + _SEP + r"wind", "Tailwind"),
]
_BUILTIN = [(re.compile(r"(?<![\w])(?:" + pattern + r")(?![\w])", re.IGNORECASE), word)
            for pattern, word in BUILTIN_FIXES]


def apply_builtin_fixes(text: str) -> str:
    for pattern, word in _BUILTIN:
        text = pattern.sub(lambda _m, w=word: w, text)
    return text


def _mixed_case(word: str) -> bool:
    """True for words like PostgreSQL, GitHub or useEffect (a capital after a lowercase letter).
    Plain English words such as "react" or "rest" are never touched."""
    return any(a.islower() and b.isupper() for a, b in zip(word, word[1:]))


def fix_vocab_casing(text: str, vocabulary: list[str] | None) -> str:
    """Restore the exact spelling of mixed-case vocabulary words, e.g. POSTgreSQL -> PostgreSQL."""
    for word in vocabulary or []:
        word = (word or "").strip()
        if word and _mixed_case(word):
            pattern = r"(?<![\w.])" + re.escape(word) + r"(?![\w])"
            text = re.sub(pattern, lambda _m, w=word: w, text, flags=re.IGNORECASE)
    return text


def postprocess(text: str, replacements: dict | None = None, strip_stop_phrase: bool = True,
                fillers: list[str] | None = None, vocabulary: list[str] | None = None,
                builtin_fixes: bool = True) -> str:
    text = " ".join((text or "").split())
    if strip_stop_phrase:
        text = _STOP_PHRASE.sub("", text)
    if fillers:
        text = remove_fillers(text, fillers)
    if builtin_fixes:
        text = apply_builtin_fixes(text)
    text = fix_vocab_casing(text, vocabulary)
    for wrong, right in (replacements or {}).items():
        if not wrong or not isinstance(right, str):
            continue
        pattern = r"(?<!\w)" + re.escape(wrong.strip()) + r"(?!\w)"
        text = re.sub(pattern, lambda _m, r=right: r, text, flags=re.IGNORECASE)
    return " ".join(text.split())


# ---------------------------------------------------------------- errors

def friendly_error(exc: Exception) -> str:
    if isinstance(exc, groq.AuthenticationError):
        return "Groq rejected the API key. Update it in settings."
    if isinstance(exc, groq.PermissionDeniedError):
        return "Groq denied access for this key or model."
    if isinstance(exc, groq.RateLimitError):
        wait = None
        try:
            wait = exc.response.headers.get("retry-after")
        except Exception:
            pass
        return f"Groq rate limit reached. Try again in {wait} s." if wait else \
            "Groq rate limit reached. Wait a minute and try again."
    if isinstance(exc, groq.APITimeoutError):
        return "Groq took too long to answer. Try again."
    if isinstance(exc, groq.APIConnectionError):
        return "Can't reach Groq. Check your internet connection."
    if isinstance(exc, groq.APIStatusError):
        if exc.status_code == 413:
            return "Recording is too large for Groq (25 MB max)."
        if exc.status_code >= 500:
            return "Groq is having problems right now. Try again soon."
        return f"Groq error {exc.status_code}."
    return "Transcription failed. See floice.log for details."


# ---------------------------------------------------------------- client

class Transcriber:
    def __init__(self, cfg: dict, api_key: str):
        self.cfg = cfg
        self.client = groq.Groq(
            api_key=api_key,
            timeout=float(cfg.get("request_timeout") or 30),
            max_retries=1,
        )
        self.prompt = build_prompt(cfg.get("prompt_style", ""), cfg.get("vocabulary", []))

    def transcribe(self, wav: bytes) -> str:
        params = dict(
            model=self.cfg.get("model") or "whisper-large-v3-turbo",
            file=("audio.wav", wav),
            temperature=0.0,
            response_format="json",
        )
        if self.prompt:
            params["prompt"] = self.prompt
        if self.cfg.get("language"):
            params["language"] = self.cfg["language"]
        try:
            result = self.client.audio.transcriptions.create(**params)
        except Exception as exc:
            log.exception("Transcription request failed")
            raise TranscribeError(friendly_error(exc)) from exc
        return (result.text or "").strip()

    def romanize(self, text: str) -> str:
        """Transliterate Devanagari words to romanized Hinglish. Returns the input on any failure."""
        try:
            resp = self.client.chat.completions.create(
                model=self.cfg.get("romanize_model") or "openai/gpt-oss-20b",
                messages=[
                    {"role": "system", "content": ROMANIZE_INSTRUCTION},
                    {"role": "user", "content": text},
                ],
                temperature=0,
                reasoning_effort="low",
                include_reasoning=False,
                max_completion_tokens=4096,
            )
            out = (resp.choices[0].message.content or "").strip()
        except Exception:
            log.exception("Romanization failed, keeping the raw transcript")
            return text
        # Guard against the model answering or summarising instead of transliterating.
        if not out or not (0.5 * len(text) <= len(out) <= 2.5 * len(text) + 20):
            log.warning("Romanization output looked wrong, keeping the raw transcript")
            return text
        return out

    def process(self, wav: bytes) -> str:
        """Full pipeline: transcribe, romanize if needed, clean up."""
        text = self.transcribe(wav)
        log.info("Raw transcript: %r", text)
        if text and self.cfg.get("romanize_devanagari", True) and DEVANAGARI.search(text):
            text = self.romanize(text)
            log.info("Romanized: %r", text)
        fillers = self.cfg.get("filler_words") if self.cfg.get("remove_fillers", True) else None
        return postprocess(text, self.cfg.get("replacements"),
                           self.cfg.get("strip_stop_phrase", True), fillers, self.cfg.get("vocabulary"),
                           self.cfg.get("builtin_fixes", True))


def validate_key(api_key: str, timeout: float = 15) -> tuple[bool, str]:
    """Cheap check (lists models). Returns (ok, message)."""
    try:
        groq.Groq(api_key=api_key, timeout=timeout, max_retries=0).models.list()
        log.info("Key check passed")
        return True, "OK"
    except Exception as exc:
        log.warning("Key validation failed: %r (cause: %r)", exc, exc.__cause__)
        return False, friendly_error(exc)


def check_key_in_background(widget, api_key: str, done, timeout: float = 15) -> None:
    """Run validate_key off the UI thread so the window never freezes.

    Calls done(ok, message) on the UI thread. Gives up after timeout + 5 s,
    so the user always gets an answer.
    """
    box: dict = {}
    log.info("Checking the API key with Groq")

    def work():
        box["result"] = validate_key(api_key, timeout)

    threading.Thread(target=work, daemon=True, name="key-check").start()
    start = time.monotonic()

    def poll():
        try:
            if not widget.winfo_exists():
                return
        except Exception:
            return
        if "result" in box:
            done(*box["result"])
        elif time.monotonic() - start > timeout + 5:
            log.warning("Key check gave no answer after %.0f s", timeout + 5)
            done(False, "Groq did not answer. Check your internet connection and try again.")
        else:
            widget.after(100, poll)

    widget.after(100, poll)
