# AI-Powered Real-Time Urban Threat Detection & Citizen Safety Platform (UrbanGuard AI)

UrbanGuard AI is an academic full-stack urban safety prototype combining CCTV video analytics with a citizen emergency reporting portal and a role-based operations dashboard. Built with **FastAPI**, **PyTorch**, **OpenCV**, **Ultralytics YOLO11**, **MySQL 8.4 / SQLAlchemy**, and **React (Vite + Tailwind CSS)**, the platform processes uploaded surveillance videos through modular AI detection pipelines, streams WebSocket alerts to operators and administrators, and tracks citizen SOS and emergency submissions on an interactive map and analytics dashboard.

> [!IMPORTANT]
> **Academic Prototype Notice:** Citizen SOS triggers and emergency reports are delivered strictly to the application's internal administrator/operator dashboard. This system does **not** automatically contact police, fire departments, or ambulance dispatch services.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Problem Statement](#problem-statement)
- [Project Objectives](#project-objectives)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Project Directory Structure](#project-directory-structure)
- [System Requirements](#system-requirements)
- [Windows Installation and Setup](#windows-installation-and-setup)
- [Running the Application (Separate CMD Windows)](#running-the-application-separate-cmd-windows)
- [API Documentation](#api-documentation)
- [Administrator Account Creation](#administrator-account-creation)
- [Testing Instructions](#testing-instructions)
- [AI Model Requirements and Limitations](#ai-model-requirements-and-limitations)
- [Security Considerations](#security-considerations)
- [Future Enhancements](#future-enhancements)
- [Project Status](#project-status)
- [License](#license)

---

## Project Overview

UrbanGuard AI integrates automated CCTV video analysis and citizen-initiated safety reporting into a single web platform with three user roles (`ADMIN`, `OPERATOR`, and `CITIZEN`):

- **Administrators (`ADMIN`)** register cameras, upload CCTV video files for AI processing, manage user accounts and roles, review incidents and evidence, monitor live alerts, manage citizen emergencies, and view geographic maps and analytics.
- **Operators (`OPERATOR`)** monitor real-time WebSocket alerts, inspect processed video jobs and annotated evidence frames/videos, triage incidents, track citizen emergency reports, and view map and analytics dashboards.
- **Citizens (`CITIZEN`)** register via the public portal, trigger one-click SOS requests or detailed emergency reports (with consent-based GPS coordinates or a manual address), and monitor the live status of their submitted reports.

The backend separates AI inference into independent modules under `backend/app/ai/` and orchestrates them via `DetectionService` and `ai_worker/worker.py`. Any unconfigured AI module degrades gracefully by reporting `model_not_configured` without crashing the server or generating synthetic threat alerts.

---

## Problem Statement

Urban monitoring teams often rely on manual review of recorded CCTV footage and disconnected citizen reporting channels, leading to delayed situational awareness during crowd buildups, potential security incidents, or localized emergencies. Academic and small-scale safety prototypes need a modular, verifiable architecture that:

1. Automates person detection, multi-frame tracking, and crowd density estimation from surveillance video without requiring proprietary cloud services.
2. Provides clear separation between verified active models and optional specialized threat-detection pipelines so missing model weights never produce false alerts.
3. Centralizes AI-generated incidents and citizen-submitted SOS/emergency reports into one role-protected dashboard with real-time notifications, audit trails, and geospatial context.

---

## Project Objectives

- Build a modular **FastAPI** backend with role-based JWT authentication (`ADMIN`, `OPERATOR`, `CITIZEN`) and persistent **MySQL 8.4** storage via **SQLAlchemy**.
- Implement an asynchronous video-processing pipeline supporting uploaded CCTV video files (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`) and an extensible `FrameSource` interface (`VideoFileFrameSource` and `RTSPFrameSource`).
- Provide **YOLO11** person detection, **ByteTrack** multi-object tracking, and cooldown-gated crowd density classification (`LOW`, `MEDIUM`, `HIGH`).
- Include modular integration pipelines for temporal violence detection (`R3D-18` / `SlowFast`) and custom **YOLO11** fire/smoke detection, with strict model-readiness checks.
- Deliver real-time alert broadcasting to authorized dashboards via **WebSockets** (`/ws/alerts`) with configurable cooldown deduplication.
- Provide a responsive **React** frontend featuring a citizen emergency/SOS portal, evidence viewer, **Leaflet + OpenStreetMap** map view, and **Recharts** analytics with CSV export.

---

## Key Features

| Feature | Implementation & Current Behavior |
| :--- | :--- |
| **YOLO11 Person Detection** | Uses Ultralytics YOLO11 (`yolo11n.pt`, COCO class `0` only) via `PersonDetector` with automatic CUDA GPU or CPU selection (`YOLO_DEVICE="auto"`). Tested and operational when weights are placed at `backend/models/yolo11n.pt`. |
| **ByteTrack-Based Tracking** | Enabled via `ENABLE_BYTETRACK=true` (`tracker="bytetrack.yaml"` using `lap`), assigning persistent track IDs across sampled video frames to count unique tracked individuals per video job. Falls back cleanly to standard YOLO11 `predict` if tracking is disabled or unavailable. |
| **Crowd Density Monitoring** | `CrowdDensityAnalyzer` classifies sampled frames into `LOW` (<= `CROWD_LOW_MAX`, default `5`), `MEDIUM` (<= `CROWD_MEDIUM_MAX`, default `15`), and `HIGH` (> `15`) based on detected person counts, with per-source cooldown gating (`CROWD_ALERT_COOLDOWN_SECONDS=45`) before raising `HIGH_CROWD_DENSITY` incidents and alerts. Implemented and tested; accuracy varies with video quality and crowd density. |
| **Violence Detection Pipeline** | `ViolenceDetector` implements a sliding temporal clip pipeline (`VIOLENCE_CLIP_LENGTH=16`, `VIOLENCE_CLIP_STRIDE=8`) supporting PyTorch `r3d_18` (`state_dict`) and TorchScript `slowfast` models (`[non_violence, violence]`). **Trained violence-detection weights are not yet configured** (`VIOLENCE_MODEL_PATH=""`), so this module remains inactive (`model_not_configured`). |
| **Fire and Smoke Detection Modules** | `FireSmokeDetector` supports either a combined custom YOLO11 fire/smoke model (`FIRE_SMOKE_MODEL_PATH`) or separate fire (`FIRE_MODEL_PATH`) and smoke (`SMOKE_MODEL_PATH`) weights, verifying expected class labels (`fire`/`flame`, `smoke`) and intentionally refusing standard COCO weights. **Trained fire/smoke weights are not yet configured**, so these modules remain inactive (`model_not_configured`). |
| **Citizen Emergency Reporting & SOS** | Authenticated users submit one-click SOS requests (`POST /api/emergency/sos`) or categorized emergency reports (`POST /api/emergency/report` across *Personal safety*, *Accident*, *Fire*, *Medical emergency*, *Suspicious activity*, and *Other*) with consent-based browser GPS coordinates or manual addresses. Submissions create linked `Incident` and `Alert` records routed strictly to the admin/operator dashboard. |
| **Admin Dashboard** | Role-protected React interface (`/dashboard`, `/cameras`, `/video`, `/incidents`, `/alerts`, `/emergencies`, `/map`, `/analytics`, and admin-only `/users`) displaying KPI metrics, AI module readiness, camera registry, and live toast notifications. |
| **Incident & Evidence Management** | Full incident lifecycle (`OPEN`, `IN_PROGRESS`, `RESOLVED`, `DISMISSED`) with severity (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), category/status filtering, bounding-box metadata, annotated evidence JPEG images, and annotated `.mp4` output videos served securely via `/api/video/evidence/{filename}`. |
| **Real-Time Alerts via WebSockets** | Authenticated WebSocket endpoint (`/ws/alerts?token=<JWT>`) restricted to `ADMIN` and `OPERATOR` accounts. `AlertService` broadcasts new threat and citizen SOS alerts immediately (`bypass_cooldown=True` for SOS/emergency reports) while deduplicating repeated AI alerts via configurable cooldown windows. |
| **Analytics & Reporting** | Backend aggregation endpoints (`/api/analytics/*`) and React **Recharts** visualizations for incident counts by category and severity, daily/weekly trends, crowd density statistics, emergency report breakdowns, and alert read/unread metrics, with client-side CSV export. |

---

## System Architecture

```mermaid
flowchart TD
    subgraph Clients["Frontend Clients (React + Vite)"]
        AdminUI["Admin / Operator Dashboard<br/>(Cameras, Video, Incidents, Alerts, Map, Analytics)"]
        CitizenUI["Citizen Safety Portal<br/>(SOS Trigger, Emergency Form, Report History)"]
    end

    subgraph API["FastAPI Backend (app/main.py)"]
        Auth["Auth & RBAC<br/>(PyJWT + pwdlib Argon2)"]
        REST["REST Routers (/api/*)<br/>auth, users, cameras, video,<br/>incidents, emergency, alerts, analytics"]
        WS["WebSocket Manager<br/>(/ws/alerts)"]
    end

    subgraph Worker["AI Processing Pipeline (ai_worker/worker.py)"]
        Source["FrameSource<br/>(VideoFileFrameSource / RTSPFrameSource)"]
        Service["DetectionService"]
        Person["PersonDetector<br/>(YOLO11n + ByteTrack)"]
        Crowd["CrowdDensityAnalyzer<br/>(LOW / MEDIUM / HIGH)"]
        Violence["ViolenceDetector<br/>(R3D-18 / SlowFast Pipeline)<br/>[Weights Not Configured]"]
        FireSmoke["FireSmokeDetector<br/>(Custom YOLO11 Pipeline)<br/>[Weights Not Configured]"]
    end

    subgraph Storage["Data & File Storage"]
        DB[("MySQL 8.4 Database<br/>(SQLAlchemy ORM)<br/>SQLite supported for tests/fallback")]
        Files["Local File Storage<br/>backend/uploads/ & backend/evidence/"]
    end

    AdminUI -- "HTTPS / Axios (JWT)" --> REST
    CitizenUI -- "HTTPS / Axios (JWT)" --> REST
    AdminUI <-- "WSS /ws/alerts (JWT)" --> WS

    REST --> Auth
    REST --> DB
    REST -- "Save Video / Read Evidence" --> Files
    REST -- "BackgroundTasks / Job Queue" --> Source
    REST -- "Citizen SOS & Emergency Alerts" --> WS

    Source --> Service
    Service --> Person
    Person --> Crowd
    Service --> Violence
    Service --> FireSmoke

    Worker -- "Store Incidents, Alerts & Job Summary" --> DB
    Worker -- "Save Annotated Frames & Video" --> Files
    Worker -- "Broadcast Threat Alerts" --> WS
```

---

## Technology Stack

### Backend & AI
- **Language & Runtime:** Python 3.12
- **Web Framework & ASGI:** FastAPI, Uvicorn, WebSockets, Python-Multipart, Pydantic v2, Pydantic Settings
- **AI & Computer Vision:** PyTorch, TorchVision, Ultralytics (YOLO11), OpenCV (`opencv-python`), NumPy, `lap` (ByteTrack linear assignment)
- **Database & ORM:** MySQL 8.4 (via PyMySQL + Cryptography), SQLAlchemy 2.x (with SQLite support for isolated testing and local fallback)
- **Security:** PyJWT (`HS256`), `pwdlib[argon2]`
- **Testing:** `pytest`, `httpx`

### Frontend & Mapping
- **Framework & Build Tool:** React 18, Vite 6
- **Styling & Icons:** Tailwind CSS v4 (`@tailwindcss/vite`), Lucide React
- **Routing & HTTP:** React Router DOM v7, Axios (with JWT Bearer interceptors and upload progress tracking)
- **Maps & Geolocation:** Leaflet, React Leaflet, OpenStreetMap tile layer
- **Charts & Notifications:** Recharts, React Hot Toast

---

## Project Directory Structure

```text
Urban-Threat-Detection/
├── .gitignore
├── README.md
├── dataset/
│   └── sample_videos/                 # Placeholder directory (videos excluded from Git)
├── backend/
│   ├── ai_worker/
│   │   ├── __init__.py
│   │   └── worker.py                  # VideoFileFrameSource, RTSPFrameSource & job processor
│   ├── app/
│   │   ├── ai/
│   │   │   ├── __init__.py
│   │   │   ├── person_detection.py    # YOLO11n person detector + ByteTrack wrapper
│   │   │   ├── crowd_detection.py     # Crowd density classifier + cooldown tracker
│   │   │   ├── violence_detection.py  # Temporal R3D-18 / SlowFast clip interface
│   │   │   └── fire_smoke_detection.py# Custom YOLO11 fire/smoke detector interface
│   │   ├── models/                    # SQLAlchemy ORM models (users, cameras, video_jobs, incidents, emergency_reports, alerts)
│   │   ├── routes/                    # FastAPI routers registered under /api
│   │   ├── schemas/                   # Pydantic request/response schemas
│   │   ├── services/                  # Business logic & DetectionService orchestrator
│   │   ├── utils/                     # JWT/Argon2 security, RBAC dependencies, safe file handling
│   │   ├── websocket/                 # WebSocket connection manager (/ws/alerts)
│   │   ├── config.py                  # Pydantic Settings configuration
│   │   ├── database.py                # SQLAlchemy engine, MySQL/SQLite config, init_db()
│   │   └── main.py                    # FastAPI app entry point, /health, /docs, /ws/alerts
│   ├── evidence/                      # Generated annotated images & videos (excluded from Git)
│   ├── models/                        # Local AI weight files, e.g., yolo11n.pt (excluded from Git)
│   ├── scripts/
│   │   ├── create_admin.py            # Interactive CLI to create an ADMIN account
│   │   ├── migrate_sqlite_to_mysql.py # Read-only SQLite-to-MySQL 8.4 migration & verification script
│   │   └── validate_test_videos.py    # OpenCV test video readability validation script
│   ├── tests/                         # Pytest test suite using isolated temporary SQLite DBs
│   ├── uploads/                       # Uploaded CCTV videos (excluded from Git)
│   ├── .env.example
│   ├── .gitignore
│   ├── pytest.ini
│   ├── README.md
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── api/                       # Axios client & domain API wrappers
    │   ├── components/                # Shared UI components & AppLayout
    │   ├── context/                   # AuthContext & AlertSocketContext
    │   ├── pages/
    │   │   ├── admin/                 # Dashboard, Cameras, VideoDetection, Incidents, Alerts, Emergencies, Map, Analytics, Users
    │   │   ├── auth/                  # LoginPage, RegisterPage
    │   │   └── citizen/               # CitizenPortalPage (SOS & emergency reporting)
    │   ├── routes/                    # Role-based ProtectedRoute
    │   ├── utils/                     # Constants, role/label/CSV formatters
    │   ├── App.jsx
    │   ├── index.css
    │   └── main.jsx
    ├── .env.example
    ├── .gitignore
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── README.md
    └── vite.config.js
```

---

## System Requirements

- **Operating System:** Windows 10 or Windows 11 (64-bit)
- **Python:** Python 3.12
- **Node.js & npm:** Node.js 18+ (recommended Node.js 20 LTS) with `npm`
- **Database:** MySQL Server 8.4 (or SQLite fallback for local development/testing)
- **Hardware (Recommended):**
  - Multi-core CPU and at least 8 GB RAM (16 GB recommended when running PyTorch/YOLO11)
  - Optional NVIDIA GPU with CUDA support for accelerated YOLO11 inference (`YOLO_DEVICE="auto"` automatically uses GPU `0` if CUDA is available, otherwise falls back to CPU)

---

## Windows Installation and Setup

Follow these steps in Windows Command Prompt (`cmd.exe`):

### 1. Clone the Repository

```cmd
git clone <repository-url>
cd Urban-Threat-Detection
```

### 2. Create and Activate the Python Virtual Environment

```cmd
cd backend
python -m venv venv
venv\Scripts\activate.bat
```

### 3. Install Backend Requirements

Upgrade `pip` (optional) and install all backend, database, AI, and testing dependencies:

```cmd
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure `backend/.env` Using `backend/.env.example`

Copy the template environment file:

```cmd
copy .env.example .env
```

Open `backend\.env` and update at least the following settings:
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` to match your MySQL 8.4 setup.
- `JWT_SECRET_KEY` with a strong, randomly generated secret string.
- `PERSON_MODEL_PATH="models/yolo11n.pt"` (ensure `yolo11n.pt` is placed at `backend/models/yolo11n.pt` for person and crowd detection).
- Keep `VIOLENCE_MODEL_PATH=""` and `FIRE_SMOKE_MODEL_PATH=""` empty unless you supply trained weights.

*(Note: If `DB_PASSWORD` and `DATABASE_URL` are left empty, `app/config.py` falls back to a local SQLite file at `backend/urban_threat_detection.db`.)*

### 5. Create and Configure the MySQL Database

Open the MySQL 8.4 CLI client (or MySQL Workbench) as an administrative user and create the database and application user (replace `<your-strong-password>` with the password configured in `backend/.env`):

```sql
CREATE DATABASE IF NOT EXISTS urban_threat_detection
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'urban_app'@'localhost'
  IDENTIFIED BY '<your-strong-password>';

GRANT ALL PRIVILEGES ON urban_threat_detection.* TO 'urban_app'@'localhost';
FLUSH PRIVILEGES;
```

Initialize the database tables from the activated backend virtual environment:

```cmd
python -c "from app.database import init_db; init_db(); print('Database initialized')"
```

*(Optional)* If migrating existing data from a local SQLite database (`urban_threat_detection.db`) into MySQL 8.4:

```cmd
python scripts\migrate_sqlite_to_mysql.py
```

### 6. Install Frontend Dependencies Using `npm ci`

Open a new Command Prompt window (or navigate back to the repository root) and install locked dependencies cleanly:

```cmd
cd ..\frontend
npm ci
```

### 7. Configure `frontend/.env` Using `frontend/.env.example`

```cmd
copy .env.example .env
```

The default `frontend/.env.example` points to the local backend server:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_WS_BASE_URL=ws://127.0.0.1:8000
```

---

## Running the Application (Separate CMD Windows)

Start the backend API server and the frontend development server in separate Windows Command Prompt windows.

### CMD Window 1 — Backend (FastAPI + Uvicorn)

```cmd
cd Urban-Threat-Detection\backend
venv\Scripts\activate.bat
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **API Base URL:** `http://127.0.0.1:8000`
- **Health Check:** `http://127.0.0.1:8000/health`
- **WebSocket Stream:** `ws://127.0.0.1:8000/ws/alerts?token=<ADMIN_OR_OPERATOR_JWT>`

*(Optional)* If you set `AUTO_PROCESS_UPLOADS=false` in `backend/.env` and prefer running video inference in a dedicated worker process, open an additional CMD window and run:

```cmd
cd Urban-Threat-Detection\backend
venv\Scripts\activate.bat
python -m ai_worker.worker
```

### CMD Window 2 — Frontend (React + Vite)

```cmd
cd Urban-Threat-Detection\frontend
npm run dev
```

- **Frontend URL:** `http://127.0.0.1:5173` (or `http://localhost:5173`)

To build the frontend for production verification:

```cmd
npm run build
```

---

## API Documentation

When the backend server is running, interactive API documentation is automatically available at:

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`

Key API route groups registered under `/api`:

| Prefix | Purpose | Access Level |
| :--- | :--- | :--- |
| `/api/auth` | Citizen registration, JSON login, OAuth2 token form, current user profile | Public / Authenticated |
| `/api/users` | User listing, provisioning (`ADMIN`/`OPERATOR`/`CITIZEN`), role and status updates | `ADMIN` (except `/me`) |
| `/api/cameras` | Register, list, update, and delete CCTV camera/stream entries | `ADMIN` (write) / `OPERATOR` (read) |
| `/api/video` | Upload CCTV videos, inspect AI module readiness, list/trigger jobs, download evidence | `ADMIN` (upload/trigger) / `OPERATOR` (read) |
| `/api/incidents` | Create, filter, update, and resolve/dismiss detected or reported incidents | `OPERATOR` / `ADMIN` (`ADMIN` to delete) |
| `/api/emergency` | Citizen SOS trigger, emergency report submission, user history, admin triage | `CITIZEN` (own) / `OPERATOR` & `ADMIN` (all) |
| `/api/alerts` | List alerts, unread counter, mark single or all alerts as read | `OPERATOR` / `ADMIN` |
| `/api/analytics` | Dashboard KPIs, category/severity breakdowns, daily/weekly trends, crowd & SOS stats | `OPERATOR` / `ADMIN` |

---

## Administrator Account Creation

Public self-registration (`/register` and `POST /api/auth/register`) creates `CITIZEN` accounts only. To create an initial `ADMIN` account safely, run the interactive provisioning script from `backend/` with the virtual environment activated:

```cmd
cd Urban-Threat-Detection\backend
venv\Scripts\activate.bat
python scripts\create_admin.py
```

The script initializes database tables if needed, prompts for the administrator's full name, email address, and password (minimum 8 characters, confirmed via masked input), hashes the password with Argon2, and creates an active `ADMIN` account. It refuses to overwrite existing users or silently promote an existing `CITIZEN` account.

Once logged in as an `ADMIN`, you can create additional `OPERATOR` or `ADMIN` accounts from the `/users` dashboard page or via `POST /api/users/`.

---

## Testing Instructions

Backend tests are written with `pytest` and configured in `backend/pytest.ini` (`--capture=sys` for Windows OpenCV/FFmpeg handle safety). All test fixtures in `backend/tests/conftest.py` monkeypatch database engines to use isolated temporary SQLite databases so your configured MySQL or local SQLite database is never modified.

Run the test suite from `backend/` with the virtual environment activated:

```cmd
cd Urban-Threat-Detection\backend
venv\Scripts\activate.bat
pytest -v
```

### Test Coverage Overview
- `tests/test_health.py` — Root endpoint, `/health` database and AI status payload, and `/docs` availability.
- `tests/test_auth.py` — Citizen registration, duplicate email rejection, JWT login, and role-based access control.
- `tests/test_incidents.py` — Incident CRUD/filtering, citizen SOS and emergency report workflows, smart alerts, and analytics aggregations.
- `tests/test_video_and_ai.py` — YOLO11 person detection loading/singleton reuse, GPU/CPU resolution, crowd density classification/cooldowns, video upload/processing, and safe fallback when weights are missing (expects `backend/models/yolo11n.pt` to be present).
- `tests/test_ai_modules_extended.py` — Extended unit and integration tests for AI detectors, alert cooldown deduplication, and authenticated `/ws/alerts` WebSocket streaming.

---

## AI Model Requirements and Limitations

Because large binary files are excluded from Git via `.gitignore`, **model weights and test videos are not included in the repository**.

| Module | Current Status | Notes & Limitations |
| :--- | :--- | :--- |
| **Person Detection (`YOLO11n`)** | **Implemented & Tested** | Uses `yolo11n.pt` (COCO class `0`) placed at `backend/models/yolo11n.pt`. Automatically uses CUDA GPU if available or falls back to CPU. |
| **ByteTrack Tracking** | **Implemented** | Uses Ultralytics `bytetrack.yaml` (`lap`) on sampled frames. Tracking continuity depends on `FRAME_SAMPLE_INTERVAL` (default `5`), camera angle, occlusion, and frame rate. |
| **Crowd Density Monitoring** | **Implemented & Tested** | Counts detected persons per sampled frame against configurable thresholds (`CROWD_LOW_MAX`, `CROWD_MEDIUM_MAX`). Accuracy varies with video resolution, lighting, camera elevation, occlusion, and crowd density. |
| **Temporal Violence Detection** | **Pipeline Implemented — Weights Not Configured** | Supports PyTorch `r3d_18` or TorchScript `slowfast` binary classifiers (`VIOLENCE_MODEL_PATH`). **Not operational out of the box** because trained weights are not configured; reports `model_not_configured` and never generates synthetic motion alerts. |
| **Fire & Smoke Detection** | **Modules Implemented — Weights Not Configured** | Supports custom-trained YOLO11 weights (`FIRE_SMOKE_MODEL_PATH`, `FIRE_MODEL_PATH`, `SMOKE_MODEL_PATH`) with class-label validation. **Not operational out of the box** because trained weights are not configured; intentionally refuses standard COCO weights and reports `model_not_configured`. |

**Additional Prototype Limitations:**
- **Video Processing Mode:** Current REST endpoints analyze uploaded video files asynchronously. `RTSPFrameSource` in `backend/ai_worker/worker.py` provides the interface for live RTSP ingestion, which is not yet wired to a live streaming daemon.
- **No External Emergency Dispatch:** Citizen SOS and emergency reports notify internal `ADMIN` and `OPERATOR` users only and do not contact public emergency services (police, fire, or medical dispatch).

---

## Security Considerations

- **Password Storage:** Passwords are hashed using **Argon2** via `pwdlib`. Plaintext passwords are never stored or returned in API responses.
- **Authentication & RBAC:** Stateless **JWT** (`HS256`) bearer tokens protect API endpoints (`get_current_user`, `require_operator_or_admin`, `require_admin`) and WebSocket connections (`/ws/alerts` validates the `token` query parameter and enforces `ADMIN`/`OPERATOR` roles).
- **Secrets & Environment Isolation:** `.env` files, database files, uploaded videos, evidence artifacts, and model weights are excluded from Git tracking. Never commit real database passwords or `JWT_SECRET_KEY` values, and always replace placeholder values from `.env.example` before running in non-local environments.
- **Upload & Path-Traversal Safeguards:** Video uploads enforce allowed extensions (`.mp4`, `.avi`, `.mov`, `.mkv`, `.webm`), content-type checks, and size limits (`MAX_UPLOAD_SIZE_MB=200`), and resolve destination/evidence paths strictly inside `backend/uploads/` and `backend/evidence/`.
- **Citizen Location Privacy:** Browser GPS sharing during emergency/SOS submission is opt-in (`location_consent`); coordinates are only persisted when consent is granted.
- **CORS & Transport Security:** Default `CORS_ORIGINS` targets local development ports (`localhost`/`127.0.0.1` on `3000` and `5173`). Any deployment beyond localhost should configure HTTPS/WSS (`TLS`), restrict `CORS_ORIGINS`, rotate `JWT_SECRET_KEY`, and enforce database TLS.

---

## Future Enhancements

- Train, evaluate, and configure dedicated weights for the temporal violence detection pipeline (`R3D-18` / `SlowFast`) and custom fire/smoke YOLO11 detection modules.
- Connect `RTSPFrameSource` to a persistent multi-camera live stream ingestion manager with health monitoring and frame-buffer management.
- Add automated database migrations (e.g., Alembic) for schema evolution across environments.
- Implement server-side refresh tokens, rate limiting, and audit logging for operator actions.
- Integrate optional external notification gateways (SMS, email, or authorized dispatch webhooks) if transitioning beyond academic prototype scope.

---

## Project Status

**Active Academic Prototype (Development / Testing Phase)**

Core platform infrastructure—authentication, RBAC, MySQL 8.4 persistence, camera registry, asynchronous video job processing, YOLO11n person detection, ByteTrack tracking, crowd density estimation, citizen SOS/emergency reporting, real-time WebSocket alerts, evidence viewing, OpenStreetMap visualization, and Recharts analytics—is implemented. Specialized threat detection for **violence**, **fire**, and **smoke** has completed integration pipelines awaiting trained model weights.

---

## License

**No license has been selected yet.**

All rights to this codebase are currently reserved by the project author(s) pending selection of an open-source or academic license.
