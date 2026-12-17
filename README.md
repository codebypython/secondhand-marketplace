# Secondhand Marketplace

A full-stack social marketplace for buying and selling secondhand goods, featuring location-based discovery, real-time interactions, and AI-assisted listing moderation.

## Overview

`secondhand-marketplace` brings listing management, buyer–seller communication, and transaction coordination into a single application.

### Core features

- JWT authentication, user profiles, and password recovery.
- Listing creation, image uploads, favorites, and location-based discovery.
- Offers, deals, meetup coordination, and private messaging.
- Interactive maps and geolocation with Leaflet.
- AI-assisted image moderation and category classification using YOLOv8.
- User reporting, blocking, and moderation workflows.

## Architecture

The application separates the frontend, marketplace API, persistence layer, and AI inference service.

| Component | Technology | Responsibility |
| --- | --- | --- |
| Frontend | Next.js 16, React 19, TypeScript | App Router interface, authentication, listings, and messaging |
| Maps | Leaflet, React Leaflet | Interactive maps, location selection, and nearby discovery |
| Backend | FastAPI, Python 3.11+, Pydantic Settings | REST API, authentication, business logic, and service integration |
| Persistence | SQLAlchemy 2.0, Alembic | Domain models, database access, and schema migrations |
| Database | PostgreSQL / SQLite | Persistent storage and lightweight local or test environments |
| AI Moderation Service | YOLOv8, Python | Image analysis, moderation, and category classification |
| Infrastructure | Docker Compose | Containerized local infrastructure |

```text
Browser
  |
  v
Next.js 16 + React 19 + Leaflet
  |
  | HTTP / REST
  v
FastAPI Backend
  |
  +-- SQLAlchemy 2.0 --> PostgreSQL / SQLite
  |
  +-- AI Moderation Service --> YOLOv8
```

The backend owns business rules, authorization, and persistence. The AI service handles inference independently of the frontend.

### Repository layout

```text
secondhand-marketplace/
├── backend/                 FastAPI application, models, migrations, and tests
├── frontend/                Next.js App Router application
├── ai-service/              AI moderation and classification service
├── docs/
│   ├── progress/            Implementation summaries
│   └── REVIVAL_PLAN.md      Security and engineering roadmap
└── README.md
```

## Security Hardening

The security hardening roadmap prioritizes password recovery, sensitive data protection, and isolation of AI service boundaries.

| Area | Hardening requirements |
| --- | --- |
| Authentication | JWT authentication, secure password hashing, and server-side validation |
| Password recovery | Cryptographically secure reset tokens, digest-only storage, expiration, and atomic single-use redemption |
| Account enumeration | Equivalent public password recovery responses for registered and unregistered addresses |
| Trusted origins | Explicit origin allowlists for reset links and HTTPS enforcement outside local development |
| Sensitive logging | Exclusion of reset tokens, token digests, and complete reset links from logs and audit records |
| Mock email delivery | Explicit `mock_emails_enabled` configuration, disabled by default and prohibited in production |
| Upload security | Canonical upload-directory containment, traversal prevention, symlink validation, and file restrictions |
| SSRF prevention | Trusted inference endpoints, restricted remote media access, destination validation, and bounded network requests |
| AI resilience | Sanitized service errors and graceful fallback to manual listing creation |

These requirements are defined in [docs/REVIVAL_PLAN.md](docs/REVIVAL_PLAN.md). Verify their implementation and regression coverage before production deployment.

## Local Quickstart

### Prerequisites

- Python 3.11 or later
- Node.js 20.9 or later and npm
- Docker with Docker Compose v2 for PostgreSQL
- Git

Run the following commands from the repository root unless otherwise specified.

### 1. Configure the environment

```bash
cp backend/.env.example backend/.env
```

Review `backend/.env` and configure database connectivity, application secrets, trusted origins, and service settings for your environment.

Keep local credentials and secrets out of version control.

### 2. Create a Python virtual environment

```bash
python -m venv .venv
```

Activate it on Linux or macOS:

```bash
source .venv/bin/activate
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Start PostgreSQL

```bash
docker compose up -d postgres
```

Alternatively, configure the backend to use SQLite for lightweight local development where supported.

### 4. Install backend dependencies

```bash
python -m pip install -e "backend[dev]"
```

### 5. Apply database migrations

Run Alembic from `backend/` because its migration path is relative to that directory.

```bash
cd backend
python -m alembic upgrade head
cd ..
```

### 6. Start the backend

```bash
uvicorn app.main:app --reload --app-dir backend
```

On Windows, the root PowerShell script can run migrations and start the API:

```powershell
.\start.ps1
```

### 7. Start the frontend

Open a separate terminal from the repository root:

```bash
cd frontend
npm install
npm run dev
```

### 8. Configure the AI moderation service

The AI service resides in `ai-service/`. Install its service-specific Python dependencies and provision the required YOLOv8 model weights before starting inference.

Configure the backend to use the trusted AI service endpoint. Keep inference configuration server-side and separate from user-supplied image references.

### Local endpoints

| Service | Default URL |
| --- | --- |
| Frontend | [http://localhost:3000](http://localhost:3000) |
| Backend API | [http://localhost:8000](http://localhost:8000) |
| Swagger UI | [http://localhost:8000/docs](http://localhost:8000/docs) |
| ReDoc | [http://localhost:8000/redoc](http://localhost:8000/redoc) |

## Docker Setup

Docker Compose provides local PostgreSQL infrastructure. Run the following commands from the repository root.

### Start the database

```bash
docker compose up -d postgres
```

### Inspect service status

```bash
docker compose ps
```

### Follow database logs

```bash
docker compose logs -f postgres
```

### Stop services

```bash
docker compose down
```

### Reset local database volumes

```bash
docker compose down -v
```

**Warning:** Removing volumes permanently deletes data stored in Compose-managed volumes. Use this command only when intentionally resetting local infrastructure.

After recreating the database, reapply migrations from `backend/`:

```bash
cd backend
python -m alembic upgrade head
```

## Verification and Testing

Run each verification command from its respective service directory with the required dependencies installed.

### Backend

```bash
cd backend
python -m pytest
python -m ruff check .
```

Run the backend tests with coverage:

```bash
python -m pytest --cov=app --cov-report=term-missing
```

### AI Moderation Service

```bash
cd ai-service
python -m pytest
```

### Frontend

```bash
cd frontend
npm run lint
npm run build
```

### Verification checklist

| Check | Working directory | Command |
| --- | --- | --- |
| Backend tests | `backend/` | `python -m pytest` |
| Backend lint | `backend/` | `python -m ruff check .` |
| AI service tests | `ai-service/` | `python -m pytest` |
| Frontend lint | `frontend/` | `npm run lint` |
| Frontend production build | `frontend/` | `npm run build` |

Security regression testing should cover reset-token lifecycle, sensitive logging, trusted origins, upload containment, SSRF prevention, AI service failures, and deterministic classification.

Tests should use isolated databases, temporary storage, and mocked external services rather than production data or live email delivery.

## Geolocation and LAN Testing

Browser geolocation requires a secure context. Native positioning generally works on `localhost` and HTTPS origins but may be unavailable when accessing the frontend through a LAN IP address over HTTP.

The application falls back to IP-based geolocation when native positioning is unavailable. For reliable location testing across devices, serve the frontend over HTTPS and grant the necessary browser permissions.

## Documentation

- [Revival Plan](docs/REVIVAL_PLAN.md) — Security requirements, AI classification improvements, regression testing, and release gates.
- [Implementation Progress](docs/progress/) — Phase-by-phase development summaries.