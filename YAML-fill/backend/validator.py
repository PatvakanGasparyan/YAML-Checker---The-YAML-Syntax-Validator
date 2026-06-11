"""
YAML syntax validation using PyYAML.

Two validation levels are supported:

  Standard (strict=False)
    Parses the document and reports PyYAML syntax errors with line/column
    numbers and a classified error_type.

  Strict (strict=True)
    Applies all standard checks plus a structure check: the top-level value
    must be a mapping (key: value pairs) or a sequence (list).  Plain scalars
    such as bare URLs, numbers, or strings are rejected with error_type
    "invalid_structure".
"""

import os
from dataclasses import asdict, dataclass
from typing import Any

import yaml

_MAX_BYTES: int = int(os.getenv("MAX_CONTENT_BYTES", str(512 * 1024)))

# ---------------------------------------------------------------------------
# Error type catalogue
# ---------------------------------------------------------------------------
ERROR_TYPE_TAB_CHARACTER  = "tab_character"
ERROR_TYPE_MISSING_COLON  = "missing_colon"
ERROR_TYPE_INDENTATION    = "indentation_error"
ERROR_TYPE_DUPLICATE_KEY  = "duplicate_key"
ERROR_TYPE_INVALID_ESCAPE = "invalid_escape"
ERROR_TYPE_UNCLOSED       = "unclosed_bracket"
ERROR_TYPE_SYNTAX         = "syntax_error"
ERROR_TYPE_STRUCTURE      = "invalid_structure"
ERROR_TYPE_EMPTY          = "empty_content"
ERROR_TYPE_TOO_LARGE      = "content_too_large"


@dataclass
class YamlError:
    """A single validation error with location and classified type."""

    message: str
    line: int | None = None
    column: int | None = None
    error_type: str = ERROR_TYPE_SYNTAX

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _extract_error_location(exc: yaml.YAMLError) -> tuple[int | None, int | None]:
    """Return (line, column) from a PyYAML exception (1-based)."""
    if hasattr(exc, "problem_mark") and exc.problem_mark is not None:
        mark = exc.problem_mark
        return mark.line + 1, mark.column + 1
    return None, None


def _classify_error(exc: yaml.YAMLError) -> str:
    """
    Map a PyYAML exception to one of the ERROR_TYPE_* constants.

    The matching is done against the raw exception message so it is resilient
    to minor PyYAML version differences.
    """
    msg = str(exc)

    if "found character '\\t'" in msg or ("tab" in msg.lower() and "cannot start" in msg.lower()):
        return ERROR_TYPE_TAB_CHARACTER

    if "mapping values are not allowed" in msg or "could not find expected ':'" in msg:
        return ERROR_TYPE_MISSING_COLON

    if (
        "expected <block end>" in msg
        or "expected <block mapping start>" in msg
        or "expected <block sequence start>" in msg
        or "bad indentation" in msg.lower()
    ):
        return ERROR_TYPE_INDENTATION

    if "duplicate key" in msg.lower() or "found duplicate anchor" in msg.lower():
        return ERROR_TYPE_DUPLICATE_KEY

    if "unknown escape character" in msg.lower():
        return ERROR_TYPE_INVALID_ESCAPE

    if "while parsing a flow" in msg.lower() or "while scanning a" in msg.lower():
        return ERROR_TYPE_UNCLOSED

    return ERROR_TYPE_SYNTAX


def _human_error_message(exc: yaml.YAMLError, error_type: str) -> str:
    """
    Return a short, human-friendly description of the error.

    We prefer our own wording over the raw PyYAML message (which is verbose
    and contains internal markers), but fall back to the raw message when no
    friendly mapping exists.
    """
    friendly: dict[str, str] = {
        ERROR_TYPE_TAB_CHARACTER: (
            "Tab character found. YAML requires spaces for indentation — replace tabs with spaces."
        ),
        ERROR_TYPE_MISSING_COLON: (
            "Missing colon. Key-value pairs must be written as  key: value."
        ),
        ERROR_TYPE_INDENTATION: (
            "Indentation error. Check that child items are indented consistently with spaces."
        ),
        ERROR_TYPE_DUPLICATE_KEY: (
            "Duplicate key. Each key must appear only once per mapping level."
        ),
        ERROR_TYPE_INVALID_ESCAPE: (
            "Invalid escape sequence inside a quoted string."
        ),
        ERROR_TYPE_UNCLOSED: (
            "Unclosed bracket or quote. Make sure every '[', '{', or '\"' has a matching close."
        ),
    }
    return friendly.get(error_type, str(exc).strip())


def _check_structure(parsed: Any) -> YamlError | None:
    """
    Return an error when *parsed* is not a mapping or sequence.

    In strict mode we reject:
    - Null documents (parsed as None): ~, null, or an empty document
    - Bare scalars: plain strings, URLs, numbers, booleans

    A plain string like 'http://localhost:8080/' is syntactically valid YAML
    but meaningless as a configuration document.
    """
    if isinstance(parsed, (dict, list)):
        return None

    if parsed is None:
        return YamlError(
            message=(
                "Invalid structure: null/empty document is not a valid configuration. "
                "Expected a YAML mapping (key: value pairs) or sequence (list)."
            ),
            line=1,
            column=1,
            error_type=ERROR_TYPE_STRUCTURE,
        )

    type_name = type(parsed).__name__
    value_preview = repr(parsed)[:60]
    return YamlError(
        message=(
            f"Invalid structure: expected a YAML mapping (key: value pairs) or "
            f"sequence (list), but got a plain {type_name}: {value_preview}"
        ),
        line=1,
        column=1,
        error_type=ERROR_TYPE_STRUCTURE,
    )


def _build_result(
    valid: bool,
    errors: list[YamlError],
    message: str | None = None,
) -> dict[str, Any]:
    first = errors[0] if errors else None
    if message is None and first is not None:
        location = ""
        if first.line is not None:
            location = f" (line {first.line}"
            if first.column is not None:
                location += f", column {first.column}"
            location += ")"
        message = f"{first.message}{location}"
    return {
        "valid": valid,
        "message": message or "YAML is valid!",
        "errors": [e.to_dict() for e in errors],
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_yaml(content: str, *, strict: bool = False) -> dict[str, Any]:
    """
    Validate *content* as YAML.

    Parameters
    ----------
    content:
        Raw YAML text to validate.
    strict:
        When True, require a mapping or sequence at the top level.  Plain
        scalar values (bare strings, numbers, URLs, …) are rejected.

    Returns
    -------
    dict with keys:
        valid      – bool
        message    – str (first error summary or "YAML is valid!")
        errors     – list of dicts:
                     { message, line, column, error_type }
    """
    # ── size guard ────────────────────────────────────────────────────────────
    if len(content.encode()) > _MAX_BYTES:
        err = YamlError(
            message=f"Content exceeds the maximum allowed size of {_MAX_BYTES // 1024} KB.",
            line=1,
            column=1,
            error_type=ERROR_TYPE_TOO_LARGE,
        )
        return _build_result(False, [err])

    # ── empty guard ───────────────────────────────────────────────────────────
    if not content.strip():
        err = YamlError(
            message="YAML content is empty.",
            line=1,
            column=1,
            error_type=ERROR_TYPE_EMPTY,
        )
        return _build_result(False, [err])

    # ── syntax check ─────────────────────────────────────────────────────────
    parsed: Any = None
    syntax_errors: list[YamlError] = []

    try:
        parsed = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        line, column = _extract_error_location(exc)
        error_type = _classify_error(exc)
        syntax_errors.append(
            YamlError(
                message=_human_error_message(exc, error_type),
                line=line,
                column=column,
                error_type=error_type,
            )
        )

    if syntax_errors:
        return _build_result(False, syntax_errors)

    # ── structure check (strict mode only) ───────────────────────────────────
    if strict:
        structure_err = _check_structure(parsed)
        if structure_err:
            return _build_result(False, [structure_err])

    # ── all good ─────────────────────────────────────────────────────────────
    structure_label = _describe_structure(parsed)
    return _build_result(True, [], message=f"YAML is valid! {structure_label}")


def _describe_structure(parsed: Any) -> str:
    """Return a short description of the top-level structure for the success message."""
    if parsed is None:
        return "Empty document (null)."
    if isinstance(parsed, dict):
        keys = len(parsed)
        return f"Mapping with {keys} top-level key{'s' if keys != 1 else ''}."
    if isinstance(parsed, list):
        items = len(parsed)
        return f"Sequence with {items} item{'s' if items != 1 else ''}."
    return f"Scalar value ({type(parsed).__name__})."
