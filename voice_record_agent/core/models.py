from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    backend: str
    ffmpeg_path: str
    device_name: str
    playback_device_name: str
    auto_switch_playback: bool
    sample_rate: int
    channels: int
    default_format: str
    output_dir: Path
    logs_dir: Path
    state_file: Path
    mp3_bitrate: str
    wav_codec: str
    stop_timeout_seconds: int
    max_record_seconds: int

    def with_overrides(self, **overrides: object) -> "AppConfig":
        sanitized = {key: value for key, value in overrides.items() if value is not None}
        return replace(self, **sanitized)


@dataclass(frozen=True)
class StartedProcess:
    pid: int
    command: list[str]


@dataclass(frozen=True)
class CaptureSession:
    pid: int
    output_file: Path
    audio_format: str
    started_at: str
    command: list[str]
    device_name: str
    ffmpeg_log_file: Path

    def to_dict(self) -> dict[str, object]:
        return {
            "pid": self.pid,
            "output_file": str(self.output_file),
            "audio_format": self.audio_format,
            "started_at": self.started_at,
            "command": self.command,
            "device_name": self.device_name,
            "ffmpeg_log_file": str(self.ffmpeg_log_file),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "CaptureSession":
        return cls(
            pid=int(payload["pid"]),
            output_file=Path(str(payload["output_file"])),
            audio_format=str(payload["audio_format"]),
            started_at=str(payload["started_at"]),
            command=[str(item) for item in payload.get("command", [])],
            device_name=str(payload["device_name"]),
            ffmpeg_log_file=Path(str(payload["ffmpeg_log_file"])),
        )


@dataclass(frozen=True)
class RecordingFile:
    index: int
    path: Path
    size_bytes: int
    size_label: str
    modified_at: str


@dataclass(frozen=True)
class AudioDevice:
    name: str
    endpoint_type: str
    status: str
    recordable: bool
    ffmpeg_backend: str | None
    note: str


@dataclass(frozen=True)
class PlaybackDevice:
    id: str
    name: str
    index: int
    is_default: bool
    is_default_communication: bool
