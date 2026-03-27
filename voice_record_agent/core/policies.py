from __future__ import annotations

from datetime import datetime
from pathlib import Path

from voice_record_agent.core.errors import UnsupportedFormatError

SUPPORTED_CAPTURE_FORMATS = {"wav", "mp3"}



def ensure_supported_format(audio_format: str) -> str:
    normalized = audio_format.lower().strip()
    if normalized not in SUPPORTED_CAPTURE_FORMATS:
        supported = ", ".join(sorted(SUPPORTED_CAPTURE_FORMATS))
        raise UnsupportedFormatError(f"Unsupported format: {audio_format}. Supported: {supported}")
    return normalized



def build_timestamped_output_path(
    output_dir: Path,
    audio_format: str,
    now: datetime | None = None,
) -> Path:
    timestamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    filename = f"capture_{timestamp}.{audio_format}"
    return output_dir / filename



def human_readable_size(size_bytes: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size_bytes)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f}{unit}"
        value /= 1024
    return f"{size_bytes}B"
