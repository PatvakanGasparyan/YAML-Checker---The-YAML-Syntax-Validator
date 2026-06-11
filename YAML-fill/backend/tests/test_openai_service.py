"""Unit tests for openai_service helpers (no real API calls)."""

import pytest

from openai_service import _strip_code_fences, compute_changes


class TestStripCodeFences:
    def test_no_fences(self):
        text = "key: value\nother: 1"
        assert _strip_code_fences(text) == text

    def test_yaml_fence(self):
        text = "```yaml\nkey: value\n```"
        assert _strip_code_fences(text) == "key: value"

    def test_yml_fence(self):
        text = "```yml\nkey: value\n```"
        assert _strip_code_fences(text) == "key: value"

    def test_plain_fence(self):
        text = "```\nkey: value\n```"
        assert _strip_code_fences(text) == "key: value"

    def test_strips_surrounding_whitespace(self):
        text = "  ```yaml\nkey: value\n```  "
        assert _strip_code_fences(text) == "key: value"


class TestComputeChanges:
    def test_identical(self):
        text = "a: 1\nb: 2"
        assert compute_changes(text, text) == []

    def test_single_changed_line(self):
        original = "a: 1\nb: 2\nc: 3"
        fixed = "a: 1\nb: 99\nc: 3"
        changes = compute_changes(original, fixed)
        assert len(changes) == 1
        assert changes[0]["type"] == "changed"
        assert changes[0]["line"] == 2
        assert changes[0]["before"] == "b: 2"
        assert changes[0]["after"] == "b: 99"

    def test_added_line(self):
        original = "a: 1"
        fixed = "a: 1\nb: 2"
        changes = compute_changes(original, fixed)
        assert any(c["type"] == "added" for c in changes)

    def test_removed_line(self):
        original = "a: 1\nb: 2"
        fixed = "a: 1"
        changes = compute_changes(original, fixed)
        assert any(c["type"] == "removed" for c in changes)

    def test_multi_line_replace(self):
        original = "a: 1\nb: 2\nc: 3"
        fixed = "a: 1\nx: 9\ny: 8\nc: 3"
        changes = compute_changes(original, fixed)
        assert len(changes) >= 1
        assert any(c["type"] in ("replaced", "changed", "added", "removed") for c in changes)
