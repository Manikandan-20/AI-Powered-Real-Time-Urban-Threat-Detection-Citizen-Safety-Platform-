"""Tests verifying Render API-only dependency manifest and AI-free API startup imports."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _parse_requirement_names(req_path: Path) -> list[str]:
    names: list[str] = []
    for raw_line in req_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        pkg = re.split(r"[<>=!~;\s\[]", line, maxsplit=1)[0].strip().lower()
        if pkg:
            names.append(pkg)
    return names


def test_requirements_render_manifest_contains_only_api_dependencies():
    req_render = BACKEND_ROOT / "requirements-render.txt"
    assert req_render.is_file()

    packages = _parse_requirement_names(req_render)
    pkg_set = set(packages)

    expected_required = {
        "fastapi",
        "uvicorn",
        "websockets",
        "python-multipart",
        "pydantic",
        "pydantic-settings",
        "python-dotenv",
        "sqlalchemy",
        "pymysql",
        "cryptography",
        "certifi",
        "pyjwt",
        "pwdlib",
        "numpy",
        "opencv-python-headless",
    }
    assert expected_required.issubset(pkg_set)

    raw_text = req_render.read_text(encoding="utf-8")
    assert "pwdlib[argon2]" in raw_text

    # Excluded AI/GPU/test packages and conflicting opencv-python must be absent
    forbidden = {
        "torch",
        "torchvision",
        "ultralytics",
        "lap",
        "opencv-python",
        "pytest",
        "httpx",
    }
    assert pkg_set.isdisjoint(forbidden)
    assert not any("nvidia" in p or "cuda" in p for p in packages)


def test_api_routes_and_main_import_without_ai_packages(tmp_path: Path):
    """Run an isolated Python subprocess blocking torch/torchvision/ultralytics/lap."""
    dummy_weights = tmp_path / "dummy_yolo.pt"
    dummy_weights.write_bytes(b"not-real-weights")

    probe_script = f"""
import importlib.abc
import sys

BLOCKED = {{"torch", "torchvision", "ultralytics", "lap"}}

class _BlockAIImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        root = fullname.split(".", 1)[0]
        if root in BLOCKED:
            raise ModuleNotFoundError(f"Blocked AI package in Render API test: {{fullname}}")
        return None

sys.meta_path.insert(0, _BlockAIImports())

import app.main
import app.config
import app.database
import app.routes
from app.routes import alerts, analytics, auth, cameras, emergency, incidents, users, video
from app.services.detection_service import DetectionService

# Confirm none of the blocked AI packages were loaded at import time
for mod_name in list(sys.modules):
    assert mod_name.split(".", 1)[0] not in BLOCKED, f"Unexpectedly imported: {{mod_name}}"

# Confirm DetectionService handles missing AI packages gracefully even if a weight path exists
app.config.settings.PERSON_MODEL_PATH = {str(dummy_weights)!r}
svc = DetectionService()
status = svc.get_models_status()
assert status["person_detection"]["status"] == "model_load_failed"
assert status["violence_detection"]["status"] == "model_not_configured"
assert status["fire_detection"]["status"] == "model_not_configured"
assert status["smoke_detection"]["status"] == "model_not_configured"
print("ISOLATED_IMPORT_OK")
"""

    env = os.environ.copy()
    env["ENVIRONMENT"] = "development"
    env["DB_PASSWORD"] = ""
    env["DATABASE_URL"] = f"sqlite:///{(tmp_path / 'isolated.db').as_posix()}"
    env["UPLOAD_DIR"] = str(tmp_path / "uploads")
    env["EVIDENCE_DIR"] = str(tmp_path / "evidence")
    env["MODELS_DIR"] = str(tmp_path / "models")
    env["PERSON_MODEL_PATH"] = ""

    result = subprocess.run(
        [sys.executable, "-c", probe_script],
        cwd=str(BACKEND_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, f"STDERR:\n{result.stderr}\nSTDOUT:\n{result.stdout}"
    assert "ISOLATED_IMPORT_OK" in result.stdout
