"""Tests for the text clean-up that runs after Whisper (no network, no microphone)."""

from floice import config
from floice.transcriber import (
    DEFAULT_FILLERS,
    PROMPT_TOKEN_BUDGET,
    apply_builtin_fixes,
    build_prompt,
    estimate_tokens,
    fix_vocab_casing,
    postprocess,
    remove_fillers,
)

VOCAB = config.DEFAULTS["vocabulary"]


def clean(text: str) -> str:
    return postprocess(text, config.DEFAULTS["replacements"], True, DEFAULT_FILLERS, VOCAB)


def test_fillers_are_removed_and_punctuation_tidied():
    assert remove_fillers("So, um, we should deploy.", DEFAULT_FILLERS) == "So we should deploy."
    assert remove_fillers("Um, I think uh the API is down.", DEFAULT_FILLERS) == "I think the API is down."
    assert remove_fillers("Umm... let me check.", DEFAULT_FILLERS) == "Let me check."
    assert remove_fillers("We need, uh, Redis. Uh, and Docker.", DEFAULT_FILLERS) == "We need Redis. And Docker."
    assert remove_fillers("Um.", DEFAULT_FILLERS) == ""


def test_fillers_do_not_touch_real_words():
    text = "The drum is loud and the umbrella is red. Uh-huh, that's right."
    assert remove_fillers(text, DEFAULT_FILLERS) == text


def test_stop_phrase_is_removed():
    assert clean("I use super base. Stop listening.") == "I use Supabase."
    assert clean("fix it, stop listening") == "fix it"
    assert clean("don't stop listening to music") == "don't stop listening to music"


def test_builtin_fixes():
    assert apply_builtin_fixes("I asked clod on git hub") == "I asked Claude on GitHub"
    assert apply_builtin_fixes("type script and post gres sequel") == "TypeScript and PostgreSQL"
    assert apply_builtin_fixes("chat g p t in v s code") == "ChatGPT in VS Code"


def test_builtin_fixes_leave_english_alone():
    for text in ["The data is in the cloud.", "I will react to that.", "Take a rest.",
                 "Get the hub cap.", "This house is for sale."]:
        assert apply_builtin_fixes(text) == text


def test_vocab_casing_only_for_mixed_case_words():
    assert fix_vocab_casing("the POSTgreSQL and github repo", VOCAB) == "the PostgreSQL and GitHub repo"
    assert fix_vocab_casing("I will react to the rest of the json", VOCAB) == "I will react to the rest of the json"


def test_prompt_fits_whisper_limit():
    prompt = build_prompt(config.ENGLISH_STYLE, VOCAB * 5)
    assert estimate_tokens(prompt) <= PROMPT_TOKEN_BUDGET
    assert prompt.startswith("So I was saying")
