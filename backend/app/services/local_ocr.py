"""Local Hebrew/English OCR for receipt images. Models stay on this machine."""

from __future__ import annotations

import logging
import threading
from io import BytesIO
from pathlib import Path

from app.services.document_storage import get_storage_root

logger = logging.getLogger(__name__)

MODEL_REPO = "Rivok/paddleocr-hebrew"
MODEL_PATTERNS = [
    "config.json",
    "charset_v2f.txt",
    "word-det/*",
    "server-svtrv2/*",
]
REQUIRED_FILES = (
    "charset_v2f.txt",
    "word-det/det.onnx",
    "server-svtrv2/ctc.onnx",
    "server-svtrv2/nrtr-encoder.onnx",
    "server-svtrv2/nrtr-decstep.onnx",
)

_engine = None
_engine_lock = threading.Lock()
_read_lock = threading.Lock()


class LocalOcrUnavailable(RuntimeError):
    """Raised when the local OCR engine or models cannot be loaded."""


def models_dir() -> Path:
    path = get_storage_root() / "ocr-models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _models_ready(path: Path) -> bool:
    return all((path / relative).is_file() for relative in REQUIRED_FILES)


def ensure_models() -> Path:
    path = models_dir()
    if _models_ready(path):
        return path
    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise LocalOcrUnavailable("huggingface_hub is not installed.") from exc
    try:
        snapshot_download(
            MODEL_REPO,
            local_dir=str(path),
            allow_patterns=MODEL_PATTERNS,
        )
    except Exception as exc:  # noqa: BLE001
        raise LocalOcrUnavailable(f"Could not download OCR models: {exc}") from exc
    if not _models_ready(path):
        raise LocalOcrUnavailable("OCR model files are incomplete.")
    return path


def _load_engine():
    global _engine
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is not None:
            return _engine
        try:
            from paddleocr_hebrew import HebrewOCR
        except ImportError as exc:
            raise LocalOcrUnavailable("paddleocr-hebrew is not installed.") from exc
        path = ensure_models()
        try:
            _engine = HebrewOCR.word(str(path))
        except Exception as exc:  # noqa: BLE001
            raise LocalOcrUnavailable(f"Could not start local OCR: {exc}") from exc
        return _engine


def _image_to_bgr(content: bytes):
    try:
        import cv2
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        raise LocalOcrUnavailable("OCR image libraries are not installed.") from exc

    try:
        image = Image.open(BytesIO(content))
        image = image.convert("RGB")
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Could not open this receipt image.") from exc
    rgb = np.asarray(image)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def read_image_text(content: bytes) -> str:
    """Return OCR text in logical Unicode order, one line per row."""
    engine = _load_engine()
    image = _image_to_bgr(content)
    with _read_lock:
        result = engine.read_array(image)
    lines = [str(line.get("text") or "").strip() for line in result.get("lines") or []]
    return "\n".join(line for line in lines if line)
