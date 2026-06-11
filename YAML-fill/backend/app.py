"""
FastAPI backend for the YAML Validator web app.

Endpoints:
- GET  /health    — liveness probe
- POST /validate  — check YAML syntax (standard or strict)
- POST /fix       — auto-fix YAML with OpenAI
"""

import logging
import os
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from openai_service import fix_yaml_with_ai
from validator import validate_yaml

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MAX_CONTENT_BYTES: int = int(os.getenv("MAX_CONTENT_BYTES", str(512 * 1024)))

_raw_origins = os.getenv("ALLOWED_ORIGINS", "*")
ALLOWED_ORIGINS: list[str] = [o.strip() for o in _raw_origins.split(",") if o.strip()]

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="YAML Validator API",
    description="Online YAML syntax checker and AI-powered auto-fixer.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# ---------------------------------------------------------------------------
# Request-ID middleware
# ---------------------------------------------------------------------------
@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = str(uuid.uuid4())[:8]
    request.state.request_id = request_id
    logger.info("[%s] %s %s", request_id, request.method, request.url.path)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------
class YamlRequest(BaseModel):
    """JSON body for validation or fix requests."""

    content: str = Field(..., description="YAML text (max 512 KB).")
    strict: bool = Field(
        False,
        description=(
            "When true, the top-level value must be a mapping or sequence. "
            "Plain scalars (bare strings, URLs, numbers) are rejected."
        ),
    )

    @field_validator("content")
    @classmethod
    def check_size(cls, value: str) -> str:
        if len(value.encode()) > MAX_CONTENT_BYTES:
            raise ValueError(
                f"Content exceeds the maximum allowed size of {MAX_CONTENT_BYTES // 1024} KB."
            )
        return value


class YamlErrorDetail(BaseModel):
    message: str
    line: int | None = None
    column: int | None = None
    error_type: str = "syntax_error"


class ValidateResponse(BaseModel):
    valid: bool
    message: str
    errors: list[YamlErrorDetail]
    strict: bool


class FixChange(BaseModel):
    line: int
    type: str
    before: str
    after: str


class FixResponse(BaseModel):
    fixed_yaml: str
    changed: bool
    message: str
    changes: list[FixChange]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/health", tags=["ops"])
def health_check() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok", "version": app.version}


@app.post("/validate", response_model=ValidateResponse, tags=["yaml"])
def validate_endpoint(payload: YamlRequest) -> ValidateResponse:
    """
    Validate YAML syntax.

    Pass `strict: true` to also reject bare scalars (plain strings, URLs, etc.)
    that are syntactically valid YAML but not useful as config documents.
    """
    mode = "strict" if payload.strict else "standard"
    logger.info("Validating YAML (%d bytes, %s).", len(payload.content.encode()), mode)

    try:
        result = validate_yaml(payload.content, strict=payload.strict)
    except Exception as exc:
        logger.exception("Unexpected error during validation.")
        raise HTTPException(status_code=500, detail="Internal server error.") from exc

    return ValidateResponse(
        valid=result["valid"],
        message=result["message"],
        errors=[YamlErrorDetail(**e) for e in result["errors"]],
        strict=payload.strict,
    )


@app.post("/fix", response_model=FixResponse, tags=["yaml"])
def fix_endpoint(payload: YamlRequest) -> FixResponse:
    """
    Auto-fix YAML using OpenAI.

    Returns the corrected YAML and a line-level change list.
    The `strict` field is accepted but ignored for fix requests.
    """
    if not payload.content.strip():
        raise HTTPException(status_code=422, detail="YAML content must not be blank.")

    logger.info("Fixing YAML (%d bytes).", len(payload.content.encode()))

    try:
        result = fix_yaml_with_ai(payload.content)
    except ValueError as exc:
        logger.warning("Configuration error during fix: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RuntimeError as exc:
        logger.error("OpenAI fix failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during fix.")
        raise HTTPException(status_code=500, detail="Internal server error.") from exc

    if result["changed"]:
        message = f"YAML was fixed — {len(result['changes'])} change(s) applied."
    else:
        message = "No changes were needed. YAML was already correct."

    return FixResponse(
        fixed_yaml=result["fixed_yaml"],
        changed=result["changed"],
        message=message,
        changes=[FixChange(**change) for change in result["changes"]],
    )
