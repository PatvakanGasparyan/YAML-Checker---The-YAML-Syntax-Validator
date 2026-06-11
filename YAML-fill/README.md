# YAML Validator

An online YAML syntax checker and AI-powered auto-fixer.  
Paste broken YAML, click **Validate**, see instant error details with line numbers and error type badges.  
Click **Fix with AI** to have GPT-4o-mini correct your YAML in one step.

---

## Features

| Feature | Details |
|---|---|
| Standard validation | PyYAML parser — line & column numbers, 7 classified error types |
| Strict validation | Rejects bare scalars, null documents, and plain URLs |
| AI auto-fix | OpenAI GPT-4o-mini corrects syntax and indentation |
| Line-level diff | Shows exactly what changed before & after the fix |
| Error type badges | `tab_character`, `missing_colon`, `indentation_error`, and more |
| Rate limiting | Nginx caps `/api/fix` at 5 req/s, general API at 20 req/s |
| Security headers | CSP, `X-Frame-Options`, `X-Content-Type-Options`, etc. |
| Production-ready | Docker, ECS Fargate, ALB, Route 53, ACM, CloudWatch via Terraform |

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI 0.115, Python 3.12, Uvicorn |
| YAML parser | PyYAML 6.0 |
| AI integration | OpenAI Python SDK 1.58, GPT-4o-mini |
| Frontend | Vanilla JS, Nginx 1.27-alpine |
| Containerisation | Docker, Docker Compose |
| CI/CD | GitHub Actions |
| Cloud | AWS ECS Fargate, ECR, ALB, Route 53, ACM, CloudWatch |
| IaC | Terraform |

---

## Quick Start — Local Development

### Prerequisites

- Docker Desktop ≥ 25
- An OpenAI API key (https://platform.openai.com/api-keys)

### 1 — Clone

```bash
git clone https://github.com/<your-org>/yaml-validator.git
cd yaml-validator
```

### 2 — Configure environment

```bash
cp .env.example .env
```

Open `.env` and set your OpenAI API key:

```
OPENAI_API_KEY=sk-proj-...
```

Or export it in your shell (Docker Compose will pick it up):

```bash
export OPENAI_API_KEY=sk-proj-...
```

### 3 — Start

```bash
docker compose up --build
```

Open **http://localhost:8080** in your browser.

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `OPENAI_API_KEY` | Yes | — | OpenAI API key — never hardcode |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | OpenAI model for fix endpoint |
| `OPENAI_TIMEOUT` | No | `60` | API timeout in seconds |
| `MAX_CONTENT_BYTES` | No | `524288` | Max YAML payload (512 KB) |
| `LOG_LEVEL` | No | `INFO` | `DEBUG` \| `INFO` \| `WARNING` \| `ERROR` |
| `ALLOWED_ORIGINS` | No | `http://localhost:8080` | Comma-separated CORS origins |
| `FRONTEND_PORT` | No | `8080` | Host port for the web UI |
| `BACKEND_HOST` | No | `localhost` | Backend hostname for Nginx (set to `backend` in Docker Compose) |
| `BACKEND_PORT` | No | `8000` | Backend port for Nginx |

---

## API Reference

### `GET /health`

Liveness probe.

```json
{ "status": "ok", "version": "1.0.0" }
```

---

### `POST /validate`

Validate YAML content.

**Request body**

```json
{
  "content": "key: value\n",
  "strict": false
}
```

| Field | Type | Default | Description |
|---|---|---|---|
| `content` | string | required | YAML text (max 512 KB) |
| `strict` | boolean | `false` | When `true`, reject bare scalars and null documents |

**Response**

```json
{
  "valid": false,
  "message": "Tab character found. YAML requires spaces... (line 3, column 1)",
  "strict": false,
  "errors": [
    {
      "message": "Tab character found. YAML requires spaces for indentation.",
      "line": 3,
      "column": 1,
      "error_type": "tab_character"
    }
  ]
}
```

**Error types**

| `error_type` | Meaning |
|---|---|
| `tab_character` | Tab used instead of spaces |
| `missing_colon` | Key-value separator missing |
| `indentation_error` | Inconsistent indentation |
| `duplicate_key` | Same key appears more than once |
| `invalid_escape` | Unknown escape sequence in a quoted string |
| `unclosed_bracket` | Unmatched `[`, `{`, or `"` |
| `syntax_error` | General parser error |
| `invalid_structure` | Strict mode: bare scalar or null at top level |
| `empty_content` | Input is blank |
| `content_too_large` | Input exceeds `MAX_CONTENT_BYTES` |

---

### `POST /fix`

Auto-fix YAML with OpenAI.

**Request body** — same as `/validate`.

**Response**

```json
{
  "fixed_yaml": "key: value\n",
  "changed": true,
  "message": "YAML was fixed — 2 change(s) applied.",
  "changes": [
    {
      "line": 3,
      "type": "changed",
      "before": "\tkey: bad",
      "after": "  key: good"
    }
  ]
}
```

---

## Docker Setup

### Local Compose

```bash
docker compose up --build          # build and start
docker compose up -d               # start in background
docker compose logs -f backend     # stream backend logs
docker compose down                # stop and remove containers
```

### Manual image build

```bash
# Backend
docker build -t yaml-validator-backend ./backend

# Frontend
docker build -t yaml-validator-frontend ./web
```

---

## CI/CD Process

Every `git push` to `main` or `develop` triggers:

```
Push to GitHub
  │
  ▼
┌─────────────────────────────────────────────────┐
│ CI Workflow                                     │
│                                                 │
│  yaml-lint     → validate docker-compose.yml   │
│                  and workflow YAML              │
│                                                 │
│  lint          → ruff check + format check     │
│                                                 │
│  test          → pytest (57 tests, coverage)   │
│                                                 │
│  security-scan → Trivy HIGH/CRITICAL CVEs      │
│                                                 │
│  docker-build  → smoke-build backend + frontend│
└─────────────────────────────────────────────────┘
  │ (only on main, only on CI success)
  ▼
┌─────────────────────────────────────────────────┐
│ Deploy Workflow                                 │
│                                                 │
│  build-and-push → Docker build → ECR push      │
│                                                 │
│  deploy         → update ECS task definition   │
│                   → wait for service stability  │
└─────────────────────────────────────────────────┘
  │
  ▼
Production Updated
```

### Required GitHub Secrets

| Secret | Description |
|---|---|
| `AWS_ACCESS_KEY_ID` | IAM user with ECR push and ECS deploy permissions |
| `AWS_SECRET_ACCESS_KEY` | Corresponding secret key |
| `AWS_REGION` | e.g. `us-east-1` |
| `ECR_REGISTRY` | ECR registry URL (e.g. `123456789.dkr.ecr.us-east-1.amazonaws.com`) |

---

## AWS Deployment

See [`terraform/README.md`](terraform/README.md) for step-by-step infrastructure provisioning.

### Architecture overview

```
Internet
  │
  ▼
Route 53 (DNS)
  │
  ▼
ACM (TLS certificate)
  │
  ▼
Application Load Balancer (HTTPS :443)
  │
  ▼
ECS Fargate Task (awsvpc network mode)
  ├── frontend container (Nginx :80)
  │     └── /api/* → proxied to localhost:8000
  └── backend container (Uvicorn :8000)
        └── OPENAI_API_KEY from SSM Parameter Store
```

### Terraform quick start

```bash
cd terraform

# 1. Set up state backend (once)
aws s3 mb s3://your-bucket-name --region us-east-1

# 2. Create terraform.tfvars
cp terraform.tfvars.example terraform.tfvars
# edit with your values

# 3. Apply
terraform init
terraform plan
terraform apply
```

---

## Project Structure

```
yaml-validator/
├── backend/
│   ├── app.py                  # FastAPI routes, Pydantic models, middleware
│   ├── validator.py            # PyYAML validation, error classification
│   ├── openai_service.py       # OpenAI client (lazy singleton), diff logic
│   ├── requirements.txt        # Production dependencies
│   ├── requirements-dev.txt    # Test and lint dependencies
│   ├── pytest.ini              # Test configuration
│   ├── Dockerfile
│   ├── .dockerignore
│   └── tests/
│       ├── test_validator.py   # Unit tests for validator.py
│       ├── test_api.py         # Integration tests for FastAPI endpoints
│       └── test_openai_service.py
├── web/
│   ├── index.html              # UI with strict-mode toggle
│   ├── app.js                  # Validate, fix, diff rendering
│   ├── style.css               # Error badges, dark-mode-ready palette
│   ├── nginx.conf.template     # Nginx config with envsubst variables
│   ├── Dockerfile
│   └── .dockerignore
├── terraform/
│   ├── main.tf                 # Provider, S3 backend
│   ├── networking.tf           # VPC, subnets, NAT, IGW
│   ├── security_groups.tf      # ALB and ECS SGs
│   ├── ecr.tf                  # ECR repositories
│   ├── ecs.tf                  # ECS cluster, task def, service, autoscaling
│   ├── alb.tf                  # ALB, ACM, listeners
│   ├── dns.tf                  # Route 53 A record
│   ├── outputs.tf
│   ├── variables.tf
│   └── README.md
├── .github/
│   └── workflows/
│       ├── ci.yml              # YAML lint, Python lint, tests, security, Docker build
│       └── deploy.yml          # ECR push, ECS deploy (triggered by CI success)
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
└── architecture.md
```

---

## Troubleshooting

### `/fix` returns 500 — OPENAI_API_KEY not set

```
ValueError: OPENAI_API_KEY environment variable is not set.
```

Set the key in `.env` or export it in your shell before `docker compose up`.

### Frontend returns 502 — backend not ready

The `frontend` service waits for the `backend` healthcheck. If the backend is
still starting, wait a few seconds and refresh. You can watch progress with:

```bash
docker compose logs -f backend
```

### Validation returns wrong line numbers

PyYAML reports errors at the point where the parser detects the problem, which
may be one or two lines after the actual mistake. Check the line indicated and
the lines immediately above it.

### Tests fail after changing `_MAX_BYTES` in tests

Use `monkeypatch.setattr(validator, "_MAX_BYTES", value)` — never
`monkeypatch.setenv` + `importlib.reload`, which leaves the module in an
altered state for subsequent tests.

---

## Security Notes

- **No secrets in source code** — all sensitive values are read from environment variables.
- **OpenAI key isolation** — in production, `OPENAI_API_KEY` is stored in AWS SSM Parameter Store and injected into the ECS task at runtime. It is never logged or exposed in API responses.
- **Non-root containers** — both the backend (`appuser`, UID 1001) and frontend (`nginx`, UID 101) run without root privileges.
- **YAML safe parsing** — `yaml.safe_load` is used exclusively; `yaml.load` (unsafe) is never called.
- **Input size limit** — payloads larger than `MAX_CONTENT_BYTES` (default 512 KB) are rejected before parsing.
- **Rate limiting** — Nginx limits `/api/fix` to 5 req/s per IP to prevent AI endpoint abuse.
- **Security headers** — CSP, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, and `Permissions-Policy` are set on every response.
