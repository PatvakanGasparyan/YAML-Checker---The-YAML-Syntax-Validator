"""
OpenAI integration for automatic YAML fixes.

Sends YAML text to the model and returns the corrected version plus a
line-level change summary computed via difflib.

Design notes
------------
- The OpenAI client is created once (lazy singleton) to avoid the overhead of
  re-instantiating connection pools on every request.
- All configuration is read from environment variables so no secrets are
  ever embedded in source code.
- OPENAI_API_KEY presence is checked at import time so a missing key fails
  loudly at startup rather than on the first user request.
"""

import difflib
import logging
import os
import re
from functools import lru_cache
from typing import Any

from openai import OpenAI

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a YAML syntax expert.

Rules:
- Fix YAML syntax and indentation errors only.
- Do not change the meaning or structure of the data unless required to produce valid YAML.
- Return ONLY the corrected YAML text — no explanations, no markdown fences, no extra commentary.
- If the YAML is already valid, return it exactly as provided."""

USER_PROMPT = (
    "Find any syntax errors in the following YAML and return the corrected version. "
    "If there are no errors, return the original text unchanged."
)

DEFAULT_MODEL: str = "gpt-4o-mini"
DEFAULT_TIMEOUT: float = 60.0


# ---------------------------------------------------------------------------
# Lazy singleton client
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _get_client() -> OpenAI:
    """
    Return a cached OpenAI client.

    Created once per process lifetime.  The cache is keyed on the function
    arguments (none here), so a single instance is reused across all requests.

    In tests, call ``_get_client.cache_clear()`` after patching env vars to
    force the client to be re-created with the test key.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY environment variable is not set.")

    timeout = float(os.getenv("OPENAI_TIMEOUT", str(DEFAULT_TIMEOUT)))
    logger.info("Initialising OpenAI client (timeout=%ss).", timeout)
    return OpenAI(api_key=api_key, timeout=timeout)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _strip_code_fences(text: str) -> str:
    """Remove markdown fences when the model wraps its response in ```yaml blocks."""
    cleaned = text.strip()
    fence_match = re.match(
        r"^```(?:ya?ml)?\s*\n?(.*?)\n?```\s*$",
        cleaned,
        re.DOTALL | re.IGNORECASE,
    )
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def compute_changes(original: str, fixed: str) -> list[dict[str, Any]]:
    """
    Build a readable list of line-level changes between *original* and *fixed*.

    Uses difflib.SequenceMatcher so the frontend can display exactly what the
    AI corrected without a separate explanation request.
    """
    if original == fixed:
        return []

    original_lines = original.splitlines()
    fixed_lines    = fixed.splitlines()
    changes: list[dict[str, Any]] = []

    matcher = difflib.SequenceMatcher(None, original_lines, fixed_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue

        if tag == "replace":
            if i2 - i1 == 1 and j2 - j1 == 1:
                changes.append({
                    "line":   i1 + 1,
                    "type":   "changed",
                    "before": original_lines[i1],
                    "after":  fixed_lines[j1],
                })
            else:
                changes.append({
                    "line":   i1 + 1,
                    "type":   "replaced",
                    "before": "\n".join(original_lines[i1:i2]),
                    "after":  "\n".join(fixed_lines[j1:j2]),
                })
        elif tag == "delete":
            changes.append({
                "line":   i1 + 1,
                "type":   "removed",
                "before": "\n".join(original_lines[i1:i2]),
                "after":  "",
            })
        elif tag == "insert":
            changes.append({
                "line":   i1 + 1,
                "type":   "added",
                "before": "",
                "after":  "\n".join(fixed_lines[j1:j2]),
            })

    return changes


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fix_yaml_with_ai(content: str) -> dict[str, Any]:
    """
    Send *content* to OpenAI and return the fixed YAML plus change details.

    Returns
    -------
    dict with keys:
        fixed_yaml – str   corrected YAML text
        changed    – bool  True if the model made any changes
        changes    – list  line-level diff entries

    Raises
    ------
    ValueError   OPENAI_API_KEY is not configured.
    RuntimeError The OpenAI API call failed or returned unusable output.
    """
    model  = os.getenv("OPENAI_MODEL", DEFAULT_MODEL)
    client = _get_client()   # reuses cached instance

    logger.info("Requesting YAML fix from model '%s'.", model)

    try:
        response = client.chat.completions.create(
            model=model,
            temperature=0.1,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role":    "user",
                    "content": f"{USER_PROMPT}\n\n```yaml\n{content}\n```",
                },
            ],
        )
    except Exception as exc:
        logger.exception("OpenAI API request failed.")
        raise RuntimeError(f"OpenAI API request failed: {exc}") from exc

    if not response.choices:
        raise RuntimeError("OpenAI returned an empty response.")

    raw_output = response.choices[0].message.content or ""
    fixed_yaml = _strip_code_fences(raw_output)

    if not fixed_yaml.strip():
        raise RuntimeError("OpenAI returned empty YAML content.")

    changes = compute_changes(content, fixed_yaml)

    logger.info(
        "Fix complete — %d change(s), model=%s, tokens=%s.",
        len(changes),
        model,
        getattr(response.usage, "total_tokens", "n/a"),
    )

    return {
        "fixed_yaml": fixed_yaml,
        "changed":    content.strip() != fixed_yaml.strip(),
        "changes":    changes,
    }
