"""Integration tests for the FastAPI endpoints using TestClient."""

import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("OPENAI_API_KEY", "sk-test-dummy")

from app import app  # noqa: E402

client = TestClient(app)


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------
class TestHealth:
    def test_returns_ok(self):
        response = client.get("/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert "version" in body


# ---------------------------------------------------------------------------
# POST /validate — standard mode
# ---------------------------------------------------------------------------
class TestValidateStandard:
    def test_valid_yaml(self):
        response = client.post("/validate", json={"content": "name: test\nversion: 1"})
        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is True
        assert body["errors"] == []
        assert body["strict"] is False

    def test_invalid_yaml_tab(self):
        response = client.post("/validate", json={"content": "key:\n\tvalue"})
        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is False
        assert body["errors"][0]["error_type"] == "tab_character"

    def test_invalid_yaml_has_line_number(self):
        response = client.post("/validate", json={"content": "key:\n\tvalue"})
        body = response.json()
        assert body["errors"][0]["line"] is not None

    def test_plain_url_valid_in_standard_mode(self):
        response = client.post("/validate", json={"content": "http://localhost:8080/"})
        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is True

    def test_empty_content(self):
        response = client.post("/validate", json={"content": ""})
        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is False
        assert body["errors"][0]["error_type"] == "empty_content"

    def test_missing_content_field(self):
        response = client.post("/validate", json={})
        assert response.status_code == 422

    def test_oversized_content(self):
        response = client.post("/validate", json={"content": "k: " + "x" * (600 * 1024)})
        assert response.status_code == 422


# ---------------------------------------------------------------------------
# POST /validate — strict mode
# ---------------------------------------------------------------------------
class TestValidateStrict:
    def test_mapping_passes_strict(self):
        response = client.post("/validate", json={"content": "key: value", "strict": True})
        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is True
        assert body["strict"] is True

    def test_sequence_passes_strict(self):
        response = client.post("/validate", json={"content": "- a\n- b", "strict": True})
        assert response.status_code == 200
        assert response.json()["valid"] is True

    def test_plain_url_fails_strict(self):
        response = client.post(
            "/validate", json={"content": "http://localhost:8080/", "strict": True}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is False
        assert body["errors"][0]["error_type"] == "invalid_structure"

    def test_plain_number_fails_strict(self):
        response = client.post("/validate", json={"content": "42", "strict": True})
        assert response.status_code == 200
        assert response.json()["valid"] is False

    def test_strict_false_is_default(self):
        response = client.post("/validate", json={"content": "hello world"})
        assert response.json()["strict"] is False

    def test_syntax_error_reported_in_strict_mode(self):
        response = client.post("/validate", json={"content": "key:\n\tbad", "strict": True})
        body = response.json()
        assert body["valid"] is False
        assert body["errors"][0]["error_type"] == "tab_character"


# ---------------------------------------------------------------------------
# POST /fix
# ---------------------------------------------------------------------------
class TestFix:
    _FIXED_YAML = "name: example\nversion: 1\n"

    def _mock_fix(self, content: str):
        return {
            "fixed_yaml": self._FIXED_YAML,
            "changed": True,
            "changes": [
                {"line": 2, "type": "changed", "before": "version 1", "after": "version: 1"}
            ],
        }

    def test_fix_returns_corrected_yaml(self):
        with patch("app.fix_yaml_with_ai", side_effect=self._mock_fix):
            response = client.post("/fix", json={"content": "name: example\nversion 1"})
        assert response.status_code == 200
        body = response.json()
        assert body["changed"] is True
        assert body["fixed_yaml"] == self._FIXED_YAML
        assert len(body["changes"]) == 1

    def test_fix_no_changes(self):
        valid_yaml = "name: example\nversion: 1\n"

        def _no_change(content):
            return {"fixed_yaml": valid_yaml, "changed": False, "changes": []}

        with patch("app.fix_yaml_with_ai", side_effect=_no_change):
            response = client.post("/fix", json={"content": valid_yaml})
        assert response.status_code == 200
        assert "No changes" in response.json()["message"]

    def test_fix_blank_content_rejected(self):
        response = client.post("/fix", json={"content": "   "})
        assert response.status_code == 422

    def test_fix_openai_error_returns_502(self):
        with patch("app.fix_yaml_with_ai", side_effect=RuntimeError("API down")):
            response = client.post("/fix", json={"content": "key: value"})
        assert response.status_code == 502

    def test_fix_config_error_returns_500(self):
        with patch("app.fix_yaml_with_ai", side_effect=ValueError("No API key")):
            response = client.post("/fix", json={"content": "key: value"})
        assert response.status_code == 500

    def test_fix_strict_field_accepted_but_ignored(self):
        with patch("app.fix_yaml_with_ai", side_effect=self._mock_fix):
            response = client.post("/fix", json={"content": "key: val", "strict": True})
        assert response.status_code == 200
