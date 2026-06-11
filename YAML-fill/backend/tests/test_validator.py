"""Unit tests for the YAML validation module."""

import pytest

from validator import (
    ERROR_TYPE_EMPTY,
    ERROR_TYPE_INDENTATION,
    ERROR_TYPE_MISSING_COLON,
    ERROR_TYPE_STRUCTURE,
    ERROR_TYPE_SYNTAX,
    ERROR_TYPE_TAB_CHARACTER,
    ERROR_TYPE_TOO_LARGE,
    validate_yaml,
)


# ---------------------------------------------------------------------------
# Valid YAML — standard mode
# ---------------------------------------------------------------------------
class TestValidYaml:
    def test_simple_mapping(self):
        result = validate_yaml("name: example\nversion: 1")
        assert result["valid"] is True
        assert result["errors"] == []

    def test_nested_mapping(self):
        assert validate_yaml("a:\n  b:\n    c: 3")["valid"] is True

    def test_sequence(self):
        assert validate_yaml("items:\n  - one\n  - two\n  - three")["valid"] is True

    def test_multiline_string(self):
        assert validate_yaml("message: |\n  Hello\n  World")["valid"] is True

    def test_boolean_and_null(self):
        assert validate_yaml("enabled: true\nvalue: null")["valid"] is True

    def test_message_contains_structure_info(self):
        result = validate_yaml("name: test\nversion: 1")
        assert "Mapping with" in result["message"] or "valid" in result["message"].lower()

    def test_sequence_message(self):
        result = validate_yaml("- a\n- b\n- c")
        assert result["valid"] is True
        assert "Sequence" in result["message"] or "valid" in result["message"].lower()


# ---------------------------------------------------------------------------
# Error type classification
# ---------------------------------------------------------------------------
class TestErrorTypes:
    def test_tab_character_error_type(self):
        result = validate_yaml("key:\n\tvalue: 1")
        assert result["valid"] is False
        assert result["errors"][0]["error_type"] == ERROR_TYPE_TAB_CHARACTER

    def test_tab_message_is_human_readable(self):
        result = validate_yaml("key:\n\tvalue: 1")
        msg = result["errors"][0]["message"].lower()
        assert "tab" in msg or "space" in msg

    def test_missing_colon_error_type(self):
        result = validate_yaml("key value\nother: 1")
        if not result["valid"]:
            assert result["errors"][0]["error_type"] in (
                ERROR_TYPE_MISSING_COLON,
                ERROR_TYPE_SYNTAX,
                ERROR_TYPE_INDENTATION,
            )

    def test_error_has_line_number(self):
        result = validate_yaml("key:\n  sub:\n    bad\t indent")
        if not result["valid"]:
            assert result["errors"][0]["line"] is not None

    def test_error_dict_has_error_type_key(self):
        result = validate_yaml("key:\n\tbad: 1")
        assert "error_type" in result["errors"][0]

    def test_valid_result_has_no_errors(self):
        result = validate_yaml("key: value")
        assert result["errors"] == []


# ---------------------------------------------------------------------------
# Strict mode — structure validation
# ---------------------------------------------------------------------------
class TestStrictMode:
    def test_plain_string_rejected(self):
        result = validate_yaml("http://localhost:8080/", strict=True)
        assert result["valid"] is False
        assert result["errors"][0]["error_type"] == ERROR_TYPE_STRUCTURE

    def test_plain_url_rejected(self):
        result = validate_yaml("https://example.com/path?q=1", strict=True)
        assert result["valid"] is False
        assert "structure" in result["errors"][0]["error_type"]

    def test_plain_number_rejected(self):
        result = validate_yaml("42", strict=True)
        assert result["valid"] is False
        assert result["errors"][0]["error_type"] == ERROR_TYPE_STRUCTURE

    def test_plain_boolean_rejected(self):
        result = validate_yaml("true", strict=True)
        assert result["valid"] is False

    def test_mapping_accepted(self):
        result = validate_yaml("key: value\nother: 1", strict=True)
        assert result["valid"] is True

    def test_sequence_accepted(self):
        result = validate_yaml("- a\n- b\n- c", strict=True)
        assert result["valid"] is True

    def test_plain_string_accepted_in_standard_mode(self):
        result = validate_yaml("http://localhost:8080/", strict=False)
        assert result["valid"] is True

    def test_syntax_error_still_reported_in_strict_mode(self):
        result = validate_yaml("key:\n\tbad_indent", strict=True)
        assert result["valid"] is False
        assert result["errors"][0]["error_type"] == ERROR_TYPE_TAB_CHARACTER

    def test_null_document_rejected_in_strict_mode(self):
        result = validate_yaml("~", strict=True)
        assert result["valid"] is False
        assert result["errors"][0]["error_type"] == ERROR_TYPE_STRUCTURE

    def test_null_document_accepted_in_standard_mode(self):
        result = validate_yaml("~", strict=False)
        assert result["valid"] is True


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------
class TestEdgeCases:
    def test_empty_string(self):
        result = validate_yaml("")
        assert result["valid"] is False
        assert result["errors"][0]["error_type"] == ERROR_TYPE_EMPTY

    def test_whitespace_only(self):
        result = validate_yaml("   \n\t  ")
        assert result["valid"] is False

    def test_oversized_content(self, monkeypatch):
        import validator as v
        # Patch the live module attribute directly so monkeypatch restores it
        # automatically — avoids importlib.reload leaving a stale _MAX_BYTES.
        monkeypatch.setattr(v, "_MAX_BYTES", 10)
        result = validate_yaml("k: " + "x" * 100)
        assert result["valid"] is False
        assert result["errors"][0]["error_type"] == v.ERROR_TYPE_TOO_LARGE

    def test_unicode_content(self):
        result = validate_yaml("greeting: こんにちは\nname: 世界")
        assert result["valid"] is True
