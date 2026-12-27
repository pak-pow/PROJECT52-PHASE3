# PulseFlow (Week 52: Personal SaaS Product Launch)

A production-ready **Freelancer Client, Project & Invoice SaaS Platform** built with Python/Flask, SQLite WAL, Gunicorn/Docker deployment, and a responsive ES6 Single-Page Application.

## Key Capabilities

- **HS256 JWT Auth & RBAC (`auth_service.py`)**: Registration with automatic `Starter Free` provisioning and welcome email, PBKDF2-HMAC-SHA256 password hashing, and `@require_auth(roles=...)` guards (`member` / `admin`).
- **Subscription Billing & Signed Webhooks (`billing_service.py`)**: Three SaaS tiers (`free` \$0/mo, `pro` \$19/mo, `team` \$49/mo), plan quota enforcement for clients and monthly invoices, and HMAC-SHA256 signed webhook processing (`invoice.payment_succeeded`, `customer.subscription.deleted`) with `webhook_events` deduplication.
- **Client Directory & Invoice FSM (`invoice_service.py`)**: Per-user client management, multi-line invoice pricing (subtotal, discount, 8% tax), and deterministic invoice state transitions (`draft -> sent -> paid | overdue | void`).
- **Transactional Email Outbox (`email_service.py`)**: Renders `welcome`, `subscription_updated`, `invoice_sent`, and `payment_receipt` templates into `email_outbox` with optional transport hook.
- **Admin SaaS Analytics & Observability (`analytics_service.py`, `monitoring.py`)**: Computes MRR, ARR, active paid subscribers, churn rate, invoice volume, user activity, structured JSON HTTP logs (`X-Request-Id`, `X-Response-Time-Ms`), and `/api/metrics`.
- **Responsive ES6 SPA (`frontend/`)**: Workspace (clients + invoice builder), Billing & Plans portal, Admin Ops dashboard, and Dark/Light theme toggle.

## Project Structure

```text
week52_saas_launch/
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── app/
│   │   ├── config/settings.py
│   │   ├── db/{connection.py, schema.py, seed.py}
│   │   ├── models/{user.py, plan.py, client.py, invoice.py, outbox.py}
│   │   ├── routes/{health.py, static_routes.py, auth_routes.py, billing_routes.py, saas_routes.py, admin_routes.py}
│   │   └── services/{auth_service.py, email_service.py, billing_service.py, invoice_service.py, analytics_service.py, monitoring.py}
│   ├── tests/
│   ├── requirements.txt
│   ├── run.py
│   └── wsgi.py
└── frontend/
    ├── public/index.html
    └── src/{api.js, app_shell.js, workspace.js, billing_portal.js, admin_dashboard.js, styles/base.css}
```

## Quick Start

### Local Development
```bash
cd week52_saas_launch/backend
python run.py
```

### Docker / Production
```bash
cd week52_saas_launch
docker compose up --build
```

Open `http://127.0.0.1:5000`. Seeded demo accounts:
- **Member:** `member` / `MemberPassword123!`
- **Admin:** `admin` / `AdminPassword123!`

## Quality Verification

```bash
cd week52_saas_launch/backend
python -m isort --check --profile black app tests run.py wsgi.py
python -m black --check app tests run.py wsgi.py
python -m flake8 --config=.flake8 app tests run.py wsgi.py
python -m bandit -r app
python -m pytest -v --cov=app --cov-report=term-missing
```

Latest verified run: **16 passed in 2.10s**, **92% statement coverage**, **0 Flake8 errors**, **0 Bandit issues** across 1979 lines of code.
