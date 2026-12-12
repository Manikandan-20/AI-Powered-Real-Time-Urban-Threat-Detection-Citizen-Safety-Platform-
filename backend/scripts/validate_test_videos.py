"""Temporary OpenCV validation script for downloaded AI test videos.

Validates video readability, metadata, and sample frames without running AI
inference or modifying backend services, database, or configuration.

Each video is checked via a child process so a native OpenCV/FFmpeg decoder
crash on one file cannot abort validation of the remaining files.

Usage (from E:\\Urban-Threat-Detection\\backend):
    python scripts\\validate_test_videos.py
"""

from pathlib import Path
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

import cv2


BACKEND_ROOT = Path(__file__).resolve().parent.parent

TEST_VIDEOS: List[Path] = [
    BACKEND_ROOT / "test_videos" / "crowd" / "crowd.mp4",
    BACKEND_ROOT / "test_videos" / "fire" / "fire.avi",
    BACKEND_ROOT / "test_videos" / "smoke" / "smoke.avi",
]

SAMPLE_FRAMES_TO_READ = 10


def _decode_fourcc(fourcc_value: float) -> str:
    code = int(fourcc_value)
    if code <= 0:
        return "UNKNOWN (raw/uncompressed)"
    chars = [chr((code >> (8 * i)) & 0xFF) for i in range(4)]
    printable = "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in chars)
    return printable.strip() or "UNKNOWN"


def _inspect_with_backend(
    video_path: Path, api_pref: int, sample_count: int = SAMPLE_FRAMES_TO_READ
) -> Dict[str, object]:
    cap = cv2.VideoCapture(str(video_path), api_pref)
    if not cap.isOpened():
        cap.release()
        return {"opened": False, "error": "cv2.VideoCapture failed to open video."}

    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        codec = _decode_fourcc(cap.get(cv2.CAP_PROP_FOURCC))
        duration_sec = (total_frames / fps) if (fps > 0 and total_frames > 0) else 0.0

        frames_read = 0
        corrupted_frames = 0
        expected_shape = None

        for idx in range(sample_count):
            ret, frame = cap.read()
            if not ret:
                if idx == 0:
                    corrupted_frames += 1
                break
            if frame is None or frame.size == 0:
                corrupted_frames += 1
                continue
            if expected_shape is None:
                expected_shape = frame.shape
            elif frame.shape != expected_shape:
                corrupted_frames += 1
                continue
            frames_read += 1

        return {
            "opened": True,
            "width": width,
            "height": height,
            "fps": fps,
            "total_frames": total_frames,
            "duration_sec": duration_sec,
            "codec": codec,
            "frames_read": frames_read,
            "corrupted_frames": corrupted_frames,
        }
    finally:
        cap.release()


def _run_single_cli(video_path: Path, api_pref: int) -> int:
    info = _inspect_with_backend(video_path, api_pref=api_pref)
    if not info.get("opened"):
        print(f"OPEN_ERROR: {info.get('error')}")
        return 2

    print(f"Resolution : {info['width']} x {info['height']}")
    print(f"FPS        : {info['fps']:.2f}")
    print(f"Frame count: {info['total_frames']}")
    if info["duration_sec"] > 0:
        print(f"Duration   : {info['duration_sec']:.2f} s")
    else:
        print("Duration   : Unavailable")
    print(f"Codec      : {info['codec']}")
    print(
        f"Sample read: {info['frames_read']} valid frame(s) read "
        f"(corrupted/empty: {info['corrupted_frames']})"
    )

    if (
        info["width"] <= 0
        or info["height"] <= 0
        or info["frames_read"] == 0
        or info["corrupted_frames"] > 0
    ):
        return 1
    return 0


def validate_video(video_path: Path) -> Tuple[bool, str]:
    print("=" * 72)
    print(f"Video: {video_path}")

    if not video_path.exists() or not video_path.is_file():
        print("Result     : FAIL (file does not exist)")
        return False, "File missing"

    size_bytes = video_path.stat().st_size
    print(f"File size  : {size_bytes / (1024 * 1024):.2f} MB ({size_bytes} bytes)")

    # Run default cv2.VideoCapture (CAP_ANY) in a child process to trap native decoder crashes
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--single", str(video_path), str(cv2.CAP_ANY)],
        capture_output=True,
        text=True,
    )
    if proc.stdout.strip():
        print(proc.stdout.strip())

    if proc.returncode == 0:
        print("Result     : PASS")
        return True, "OK"

    # Diagnose native crash or decoder issue using Windows Media Foundation (CAP_MSMF)
    msmf_proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--single", str(video_path), str(cv2.CAP_MSMF)],
        capture_output=True,
        text=True,
    )
    msmf_ok = msmf_proc.returncode == 0
    if proc.returncode < 0 or proc.returncode > 255:
        reason = (
            f"Default OpenCV (CAP_ANY/FFmpeg) crashed during frame read (exit code {proc.returncode})"
        )
        if msmf_ok:
            print("Diagnostic : Readable with cv2.CAP_MSMF (uncompressed DIB AVI incompatible with default FFmpeg build).")
            if msmf_proc.stdout.strip():
                print(msmf_proc.stdout.strip())
            reason += "; readable via CAP_MSMF (convert to H.264 MP4 or use CAP_MSMF)"
    else:
        reason = f"Validation failed (exit code {proc.returncode})"

    print(f"Result     : FAIL ({reason})")
    return False, reason


def main(argv: Optional[List[str]] = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) == 3 and args[0] == "--single":
        return _run_single_cli(Path(args[1]), int(args[2]))

    results = []
    for path in TEST_VIDEOS:
        passed, reason = validate_video(path)
        results.append((path, passed, reason))

    print("=" * 72)
    print("SUMMARY")
    all_passed = True
    for path, passed, reason in results:
        status_text = "PASS" if passed else f"FAIL ({reason})"
        print(f" - {path.relative_to(BACKEND_ROOT)}: {status_text}")
        if not passed:
            all_passed = False

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
