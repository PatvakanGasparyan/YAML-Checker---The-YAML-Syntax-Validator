# YAML Validator — Architecture Document

## 1. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│  Browser                                                            │
│  index.html + app.js + style.css                                    │
│  (strict-mode toggle, error badges, AI fix diff view)              │
└────────────────────────┬────────────────────────────────────────────┘
                         │ HTTP (same-origin via Nginx proxy)
                         ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Nginx 1.27-alpine (Frontend Container)                             │
│  • Serves static assets                                             │
│  • Proxies /api/* → FastAPI backend                                 │
│  • Rate limiting: 20 req/s general, 5 req/s /fix                   │
│  • Security headers: CSP, X-Frame-Options, etc.                    │
│  • BACKEND_HOST configurable via envsubst (compose vs ECS)         │
└────────────────────────┬────────────────────────────────────────────┘
                         │ HTTP (internal network)
                         ▼
┌─────────────────────────────────────────────────────────────────────┐
│  FastAPI 0.115 (Backend Container)                                  │
│  • Request-ID middleware (tracing)                                  │
│  • CORS middleware (configurable origins)                           │
│  • Input size guard (MAX_CONTENT_BYTES)                             │
│  • /health   → liveness probe                                       │
│  • /validate → YAML validation (standard + strict)                  │
│  • /fix      → YAML auto-fix via OpenAI                             │
└───────────┬────────────────────────────────┬────────────────────────┘
            │                                │
            ▼                                ▼
┌─────────────────────┐          ┌─────────────────────────────────────┐
│  validator.py       │          │  openai_service.py                  │
│  • PyYAML safe_load │          │  • Lazy singleton OpenAI client     │
│  • 10 error types   │          │  • GPT-4o-mini (configurable model) │
│  • Strict mode      │          │  • difflib line-level change log    │
│  • Error classify   │          │  • Strips markdown fences           │
└─────────────────────┘          └──────────────┬──────────────────────┘
                                                │ HTTPS
                                                ▼
                                 ┌──────────────────────────┐
                                 │  OpenAI API              │
                                 │  (external service)      │
                                 └──────────────────────────┘
```

---

## 2. Component Diagram

### Backend Modules

```
app.py
├── Imports: validator.py, openai_service.py
├── Pydantic models
│   ├── YamlRequest  {content: str, strict: bool}
│   ├── YamlErrorDetail {message, line, column, error_type}
│   ├── ValidateResponse {valid, message, errors[], strict}
│   ├── FixChange {line, type, before, after}
│   └── FixResponse {fixed_yaml, changed, message, changes[]}
└── Routes
    ├── GET  /health
    ├── POST /validate → validate_yaml()
    └── POST /fix      → fix_yaml_with_ai()

validator.py
├── Constants: ERROR_TYPE_* (10 types)
├── YamlError dataclass
├── _extract_error_location(exc) → (line, column)
├── _classify_error(exc) → error_type str
├── _human_error_message(exc, error_type) → str
├── _check_structure(parsed) → YamlError | None
├── _build_result(valid, errors, message) → dict
├── _describe_structure(parsed) → str
└── validate_yaml(content, *, strict) → dict  ← public API

openai_service.py
├── _get_client() → OpenAI  [lru_cache singleton]
├── _strip_code_fences(text) → str
├── compute_changes(original, fixed) → list[dict]
└── fix_yaml_with_ai(content) → dict  ← public API
```

### Frontend Modules

```
index.html
├── Textarea (YAML input)
├── Strict mode toggle (checkbox)
├── Validate button → validateYaml()
└── Fix button → fixYaml()

app.js
├── ERROR_TYPE_META (badge label + CSS class per error type)
├── errorTypeBadge(error_type) → HTML string
├── renderErrorItem(error) → HTML string
├── renderResult(result, type) → void
├── validateYaml() → POST /api/validate
└── fixYaml() → POST /api/fix

style.css
├── .strict-toggle — toggle switch component
├── .badge, .mode-badge — valid/strict status badges
├── .error-badge — per-error-type colour coding
└── .error-item — error card layout
```

---

## 3. Request Flow

### Validate request

```
Browser
  │  POST /api/validate  {"content": "...", "strict": false}
  ▼
Nginx (/api/ location)
  │  rate_limit check (20 req/s zone)
  │  proxy_pass http://backend:8000/validate
  ▼
FastAPI app.py
  │  add_request_id middleware → X-Request-ID header
  │  CORSMiddleware → checks Origin
  │  YamlRequest.check_size validator → rejects if > MAX_CONTENT_BYTES
  │  validate_endpoint(payload)
  ▼
validator.validate_yaml(content, strict=False)
  │  size guard (redundant but defensive)
  │  empty guard
  │  yaml.safe_load(content)
  │    ├── OK  → _check_structure (strict only) → _describe_structure
  │    └── Exc → _extract_error_location → _classify_error → _human_error_message
  │  _build_result(valid, errors)
  ▼
FastAPI → 200 ValidateResponse JSON
  ▼
Nginx → Browser
  │  renderResult(result, "validate")
  │  renderErrorItem(error) + errorTypeBadge(error_type)
  ▼
User sees error cards or "YAML is valid!" badge
```

### Fix request

```
Browser
  │  POST /api/fix  {"content": "..."}
  ▼
Nginx (/api/fix location — stricter rate limit: 5 req/s)
  │  proxy_pass http://backend:8000/fix
  ▼
FastAPI fix_endpoint(payload)
  │  blank content guard
  │  fix_yaml_with_ai(content)
  ▼
openai_service
  │  _get_client() → cached OpenAI instance
  │  chat.completions.create(model, messages)
  ▼
OpenAI API (gpt-4o-mini, temperature=0.1)
  ▼
openai_service
  │  _strip_code_fences(raw_output)
  │  compute_changes(original, fixed) → difflib SequenceMatcher
  ▼
FastAPI → 200 FixResponse JSON
  ▼
Browser
  │  renderResult(result, "fix")
  │  shows fixed YAML + line diff
```

---

## 4. Validation Logic

### Error Classification Tree

```
yaml.safe_load raises YAMLError
  │
  ├── "found character '\t'" or "tab … cannot start"
  │     → tab_character
  │
  ├── "mapping values are not allowed" or "could not find expected ':'"
  │     → missing_colon
  │
  ├── "expected <block end|mapping|sequence>" or "bad indentation"
  │     → indentation_error
  │
  ├── "duplicate key" or "found duplicate anchor"
  │     → duplicate_key
  │
  ├── "unknown escape character"
  │     → invalid_escape
  │
  ├── "while parsing a flow" or "while scanning a"
  │     → unclosed_bracket
  │
  └── (anything else)
        → syntax_error

Strict mode additional check (_check_structure):
  parsed is dict or list  → OK
  parsed is None          → invalid_structure ("null document rejected")
  parsed is scalar        → invalid_structure ("bare scalar rejected")
```

### Validation Pipeline

```
Input content
  │
  ├── len(content.encode()) > _MAX_BYTES?   → content_too_large
  ├── not content.strip()?                  → empty_content
  ├── yaml.safe_load error?                 → classified syntax error
  └── strict and not (dict|list)?           → invalid_structure
      │
      └── all pass → YAML is valid! + structure description
```

---

## 5. AWS Deployment Architecture

```
                           ┌─────────────────┐
                           │   Route 53      │
                           │  A alias record │
                           └────────┬────────┘
                                    │
                           ┌────────▼────────┐
                           │  ACM (TLS cert) │
                           │  *.yourdomain   │
                           └────────┬────────┘
                                    │ HTTPS :443
                           ┌────────▼────────┐
                           │ Application     │
                           │ Load Balancer   │
                           └────────┬────────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              │         Private Subnets (multi-AZ)         │
              │                                            │
              │  ┌────────────────────────────────────┐   │
              │  │  ECS Fargate Task (awsvpc)          │   │
              │  │                                    │   │
              │  │  ┌─────────────┐  ┌─────────────┐ │   │
              │  │  │  Frontend   │  │  Backend    │ │   │
              │  │  │  Nginx :80  │──▶  FastAPI    │ │   │
              │  │  │             │  │  :8000      │ │   │
              │  │  └─────────────┘  └──────┬──────┘ │   │
              │  │                          │        │   │
              │  └──────────────────────────┼────────┘   │
              │                             │             │
              └─────────────────────────────┼─────────────┘
                                            │ HTTPS
                                   ┌────────▼────────┐
                                   │  SSM Parameter  │
                                   │  /yaml-validator│
                                   │  /openai-api-key│
                                   └─────────────────┘
                                            │
                                   ┌────────▼────────┐
                                   │  OpenAI API     │
                                   │  (external)     │
                                   └─────────────────┘

Support services:
  ECR     — stores backend and frontend Docker images
  CloudWatch Logs — /ecs/yaml-validator-backend  /ecs/yaml-validator-frontend
  Auto Scaling — ECS service scales 1–4 tasks on CPU/memory
```

### Networking

| Resource | CIDR / Detail |
|---|---|
| VPC | `10.0.0.0/16` |
| Public subnets (2 AZs) | `10.0.1.0/24`, `10.0.2.0/24` |
| Private subnets (2 AZs) | `10.0.10.0/24`, `10.0.11.0/24` |
| NAT Gateway | 1 per AZ (HA) |
| ALB SG | Inbound :443 from `0.0.0.0/0` |
| ECS SG | Inbound :80 from ALB SG only |

---

## 6. CI/CD Pipeline

```
Developer
  │
  git push main / open PR
  │
  ▼
┌──────────────── CI Workflow ───────────────────────────────────────────┐
│                                                                        │
│  yaml-lint        yamllint on docker-compose.yml + .github/workflows/ │
│                                                                        │
│  lint             ruff check + ruff format --check (Python)           │
│                                                                        │
│  test             pytest -v --cov  (57 tests, unit + integration)     │
│                   coverage uploaded to Codecov                         │
│                                                                        │
│  security-scan    Trivy fs scan — HIGH/CRITICAL CVEs block the build  │
│                                                                        │
│  docker-build     Build backend + frontend images (cache via GHA)     │
│  (needs: yaml-lint, lint, test)                                       │
└────────────────────────────────────────────────────────────────────────┘
  │ on: workflow_run CI success + branch == main
  ▼
┌──────────────── Deploy Workflow ───────────────────────────────────────┐
│                                                                        │
│  build-and-push   docker build → ECR push                             │
│                   Tags: sha-<full-sha>, latest                         │
│                                                                        │
│  deploy           aws ecs describe-task-definition                    │
│                   → render backend image → render frontend image       │
│                   → aws ecs deploy (waits for stability)              │
└────────────────────────────────────────────────────────────────────────┘
  │
  ▼
Production Updated
```

---

## 7. Scaling Strategy

| Trigger | Threshold | Action |
|---|---|---|
| CPU utilisation | > 70% for 3 min | +1 ECS task |
| CPU utilisation | < 30% for 5 min | -1 ECS task |
| Min tasks | — | 1 |
| Max tasks | — | 4 |

The application is stateless (no database, no session state), so horizontal
scaling is transparent. The ALB distributes traffic across tasks in multiple AZs.

**Cost optimisation:** Fargate Spot can be used for non-production environments
(set `capacity_provider_strategy` in `ecs.tf`).

---

## 8. Security Considerations

| Layer | Control |
|---|---|
| Secrets | SSM Parameter Store (production) / `.env` file (local only, git-ignored) |
| Container privilege | Non-root user (UID 1001 backend, UID 101 nginx) |
| YAML parsing | `yaml.safe_load` exclusively — no code execution |
| Input validation | Pydantic size validator + validator.py size guard |
| CORS | Configurable `ALLOWED_ORIGINS`; `allow_credentials=False` |
| TLS | ACM certificate, HTTPS-only ALB listener, HTTP → HTTPS redirect |
| Network | ECS tasks in private subnets; ALB in public subnets |
| Rate limiting | Nginx: 5 req/s on `/api/fix`, 20 req/s general |
| Security headers | CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, Permissions-Policy |
| CVE scanning | Trivy on every CI run — HIGH/CRITICAL blocks the pipeline |
| API key rotation | Replace SSM parameter + ECS service redeploy (no code change needed) |

---

## 9. Observability

| Signal | Source | Destination |
|---|---|---|
| Application logs | Uvicorn + FastAPI logger | CloudWatch Logs `/ecs/yaml-validator-backend` |
| Access logs | Nginx | CloudWatch Logs `/ecs/yaml-validator-frontend` |
| ALB access logs | ALB | S3 bucket |
| Request tracing | `X-Request-ID` middleware | Propagated in all log lines |
| Health checks | ALB target group (HTTP `/health`) | ECS task replacement on failure |
| Coverage | pytest-cov | Codecov (CI badge) |

Log format:

```
2026-06-09 14:22:01,123 [INFO] app [a1b2c3d4] POST /validate
2026-06-09 14:22:01,145 [INFO] app Validating YAML (412 bytes, standard).
```

Every request gets an 8-character `request_id` that appears in all log lines
for that request, making cross-service correlation straightforward.
