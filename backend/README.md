# AI-Powered Real-Time Urban Threat Detection & Citizen Safety Platform (Backend)

An academic final-year project backend built with **FastAPI**, **SQLAlchemy (MySQL 8.4 / SQLite)**, **OpenCV**, **PyTorch**, and **Ultralytics YOLO11**. It provides CCTV video ingestion, modular AI threat analysis (person detection & tracking, crowd density estimation, temporal violence detection interface, and custom fire/smoke detection), citizen SOS/emergency reporting, smart cooldown-gated WebSocket alerts, JWT role-based authentication, and analytics APIs.

> **Academic Prototype Notice:** Citizen SOS requests and emergency reports are delivered strictly to the application's administrator/operator dashboard. This prototype does not directly contact police, fire departments, or ambulance dispatch services.

---

## Backend Architecture

- **API Layer (`app/routes/`)**: REST endpoints under `/api/*`, health/root endpoints (`/`, `/health`), interactive Swagger docs (`/docs`), and WebSocket alert streaming (`/ws/alerts`).
- **Service Layer (`app/services/`)**: Business logic for authentication, video job orchestration, incident management, citizen emergency reporting, smart alert cooldowns, and dashboard analytics.
- **AI Modules (`app/ai/`)**:
  - `person_detection.py`: Ultralytics YOLO11 person detector with optional ByteTrack tracking and bounding-box evidence rendering.
  - `crowd_detection.py`: Crowd density classifier (`LOW`, `MEDIUM`, `HIGH`) with per-source cooldown gating.
  - `violence_detection.py`: Temporal video-clip interface for PyTorch `r3d_18` or TorchScript `slowfast` action-recognition models.
  - `fire_smoke_detection.py`: Custom-trained YOLO11 fire/smoke detector (never assumes COCO weights detect fire or smoke).
- **Data Layer (`app/models/`, `app/database.py`)**: SQLAlchemy 2.x ORM models backed by MySQL 8.4 (via PyMySQL) with `DATETIME(6)` UTC timestamps, InnoDB foreign-key constraints, connection pooling, and automatic startup table creation (with SQLite supported for isolated tests). Videos and annotated evidence images are stored on disk (`uploads/`, `evidence/`) with paths saved in the database.
- **AI Worker (`ai_worker/worker.py`)**: Modular pipeline supporting both automatic FastAPI background execution (`AUTO_PROCESS_UPLOADS=true`) and standalone polling worker execution (`python -m ai_worker.worker`), with an extensible `FrameSource` interface (`VideoFileFrameSource` and `RTSPFrameSource`).

---

## Folder Structure

```text
backend/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── camera.py
│   │   ├── video_job.py
│   │   ├── incident.py
│   │   ├── emergency_report.py
│   │   └── alert.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── camera.py
│   │   ├── video.py
│   │   ├── incident.py
│   │   ├── emergency_report.py
│   │   ├── alert.py
│   │   └── analytics.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── users.py
│   │   ├── cameras.py
│   │   ├── video.py
│   │   ├── incidents.py
│   │   ├── emergency.py
│   │   ├── alerts.py
│   │   └── analytics.py
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_service.py
│   │   ├── video_service.py
│   │   ├── detection_service.py
│   │   ├── incident_service.py
│   │   ├── alert_service.py
│   │   ├── emergency_service.py
│   │   └── analytics_service.py
│   ├── ai/
│   │   ├── __init__.py
│   │   ├── person_detection.py
│   │   ├── violence_detection.py
│   │   ├── crowd_detection.py
│   │   └── fire_smoke_detection.py
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── security.py
│   │   ├── dependencies.py
│   │   └── file_handler.py
│   └── websocket/
│       ├── __init__.py
│       └── manager.py
├── ai_worker/
│   ├── __init__.py
│   └── worker.py
├── uploads/
├── evidence/
├── models/
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_health.py
│   ├── test_auth.py
│   ├── test_incidents.py
│   └── test_video_and_ai.py
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Requirements & Setup (Windows)

- **Python version:** Python 3.12
- **Virtual environment:** `E:\Urban-Threat-Detection\backend\venv`

### 1. Activate the Virtual Environment (Windows CMD)

```cmd
cd /d E:\Urban-Threat-Detection\backend
venv\Scripts\activate.bat
```

### 2. Install Dependencies

Install core API, authentication, and testing dependencies (or full `requirements.txt` including `torch` and `ultralytics`):

```cmd
pip install -r requirements.txt
```

If you want to install only the lightweight API, JWT, password-hashing, and test packages first (without large PyTorch/Ultralytics downloads):

```cmd
pip install PyJWT pwdlib[argon2] pytest httpx
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and set a strong `JWT_SECRET_KEY`:

```cmd
copy .env.example .env
```

### 4. Database Initialization & Migration

Tables initialize automatically in the configured MySQL 8.4 (or SQLite) database when the FastAPI app or AI worker starts via `init_db()`.

To manually initialize tables:

```cmd
python -c "from app.database import init_db; init_db(); print('Database initialized')"
```

To migrate existing records from `urban_threat_detection.db` to MySQL 8.4 (after creating `.env`):

```cmd
python scripts\migrate_sqlite_to_mysql.py
```

### 5. Start the FastAPI Server

From `E:\Urban-Threat-Detection\backend`:

```cmd
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Root Endpoint:** `http://127.0.0.1:8000/`
- **Health Endpoint:** `http://127.0.0.1:8000/health`
- **Swagger Documentation:** `http://127.0.0.1:8000/docs`
- **WebSocket Alerts:** `ws://127.0.0.1:8000/ws/alerts?token=<ADMIN_OR_OPERATOR_JWT>`

### 6. Run the Standalone AI Worker

If you set `AUTO_PROCESS_UPLOADS=false` in `.env` (or want a dedicated background worker process polling `PENDING` jobs):

```cmd
cd /d E:\Urban-Threat-Detection\backend
venv\Scripts\activate.bat
python -m ai_worker.worker
```

### 7. Run Automated Tests

```cmd
cd /d E:\Urban-Threat-Detection\backend
venv\Scripts\activate.bat
pytest -v
```

---

## Configuring AI Model Weights

All AI modules degrade safely when weights or ML libraries are missing, reporting `model_not_configured` without throwing errors or generating fake threat alerts.

### Person Detection & Crowd Counting (YOLO11 + ByteTrack)

1. Download or place your YOLO11 weights (e.g. `yolo11n.pt`) inside `E:\Urban-Threat-Detection\backend\models\yolo11n.pt`.
2. Verify `PERSON_MODEL_PATH="models/yolo11n.pt"` in `.env`.
3. Install `ultralytics`, `torch`, `torchvision`, and `lap` (for ByteTrack tracking).

### Temporal Violence Detection (R3D-18 / SlowFast)

1. Train or obtain a binary violence classification checkpoint (`[non_violence, violence]`) for `r3d_18` (`state_dict`) or a TorchScript `slowfast` model.
2. Save the checkpoint under `backend\models\violence_r3d18.pth` (or similar).
3. Configure in `.env`:
   - `VIOLENCE_MODEL_PATH="models/violence_r3d18.pth"`
   - `VIOLENCE_MODEL_ARCH="r3d_18"` (or `"slowfast"`)
   - `VIOLENCE_CLIP_LENGTH=16`
   - `VIOLENCE_CONFIDENCE_THRESHOLD=0.70`

### Fire and Smoke Detection (Custom YOLO11)

1. Train a YOLO11 object detection model on a fire/smoke dataset whose class labels include `fire` and/or `smoke`.
2. Save the trained weights (e.g. `backend\models\fire_smoke_yolo11.pt`).
3. Set `FIRE_SMOKE_MODEL_PATH="models/fire_smoke_yolo11.pt"` in `.env`.

---

## Current Limitations

- **Academic Prototype Scope:** Citizen SOS requests and emergency reports notify the internal admin/operator dashboard only and do not interface with external emergency dispatch services.
- **Model Weights Not Bundled:** Pretrained/custom weights for YOLO11 (`yolo11n.pt`), temporal violence (`R3D-18`/`SlowFast`), and custom fire/smoke detection are not bundled in the repository and must be supplied by the operator.
- **RTSP Live Streaming:** `RTSPFrameSource` provides the frame-capture interface for future live camera workers; the current REST endpoints process uploaded CCTV video files asynchronously.
- **Database Engine:** Configured for MySQL 8.4 via PyMySQL in `.env` (with local SQLite retained as backup/rollback and for isolated `pytest` runs).
