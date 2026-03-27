from __future__ import annotations

from pathlib import Path
from typing import Protocol

from voice_record_agent.core.models import (
    AppConfig,
    AudioDevice,
    CaptureSession,
    PlaybackDevice,
    StartedProcess,
)


class RecorderBackend(Protocol):
    def ensure_available(self, ffmpeg_path: str) -> None:
        ...

    def list_output_capture_devices(self, config: AppConfig) -> list[str]:
        ...

    def record_for_duration(
        self,
        config: AppConfig,
        output_file: Path,
        audio_format: str,
        duration_seconds: int,
        ffmpeg_log_file: Path,
    ) -> list[str]:
        ...

    def start_recording(
        self,
        config: AppConfig,
        output_file: Path,
        audio_format: str,
        ffmpeg_log_file: Path,
    ) -> StartedProcess:
        ...

    def stop_recording(self, pid: int, timeout_seconds: int) -> None:
        ...

    def is_process_running(self, pid: int) -> bool:
        ...

    def convert_wav_to_mp3(
        self,
        config: AppConfig,
        input_file: Path,
        output_file: Path,
        bitrate: str,
        overwrite: bool,
    ) -> list[str]:
        ...


class AudioDeviceProvider(Protocol):
    def list_audio_devices(self, capture_device_names: list[str]) -> list[AudioDevice]:
        ...


class PlaybackRouter(Protocol):
    def is_available(self) -> bool:
        ...

    def get_default_playback_device(self) -> PlaybackDevice | None:
        ...

    def set_default_playback_device(
        self,
        *,
        device_name: str | None = None,
        device_id: str | None = None,
    ) -> PlaybackDevice:
        ...


class StateStore(Protocol):
    def load_active_session(self) -> CaptureSession | None:
        ...

    def save_active_session(self, session: CaptureSession) -> None:
        ...

    def clear_active_session(self) -> None:
        ...
