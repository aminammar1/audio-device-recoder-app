from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from voice_record_agent.core.errors import (
    AlreadyRecordingError,
    AudioRoutingError,
    ConfigurationError,
    InvalidDeviceError,
    LoopbackBackendUnavailableError,
    NotRecordingError,
    RecordingNotFoundError,
)
from voice_record_agent.core.models import AppConfig, AudioDevice, CaptureSession, RecordingFile
from voice_record_agent.core.policies import (
    build_timestamped_output_path,
    ensure_supported_format,
    human_readable_size,
)
from voice_record_agent.core.ports import AudioDeviceProvider, PlaybackRouter, RecorderBackend, StateStore


class CaptureService:
    def __init__(
        self,
        config: AppConfig,
        recorder_backend: RecorderBackend,
        audio_device_provider: AudioDeviceProvider,
        state_store: StateStore,
        logger: logging.Logger,
        playback_router: PlaybackRouter | None = None,
    ) -> None:
        self.config = config
        self.recorder_backend = recorder_backend
        self.audio_device_provider = audio_device_provider
        self.state_store = state_store
        self.logger = logger
        self.playback_router = playback_router

    def record_once(
        self,
        device_name: str | None = None,
        sample_rate: int | None = None,
        channels: int | None = None,
        audio_format: str | None = None,
        output_dir: Path | None = None,
        duration_seconds: int | None = None,
    ) -> Path:
        active_session = self.state_store.load_active_session()
        if active_session and self.recorder_backend.is_process_running(active_session.pid):
            raise AlreadyRecordingError(str(active_session.output_file))
        if active_session:
            self.logger.warning("Clearing stale recording state for PID %s", active_session.pid)
            self.state_store.clear_active_session()

        effective_config = self._build_effective_config(
            device_name=device_name,
            sample_rate=sample_rate,
            channels=channels,
            output_dir=output_dir,
        )
        selected_format = ensure_supported_format(audio_format or effective_config.default_format)
        seconds = max(1, duration_seconds or effective_config.max_record_seconds)

        self._validate_device(effective_config)
        effective_config.output_dir.mkdir(parents=True, exist_ok=True)
        output_file = build_timestamped_output_path(effective_config.output_dir, selected_format)
        ffmpeg_log_file = effective_config.logs_dir / "ffmpeg-capture.log"

        with self._temporary_playback_routing(effective_config):
            self.recorder_backend.record_for_duration(
                config=effective_config,
                output_file=output_file,
                audio_format=selected_format,
                duration_seconds=seconds,
                ffmpeg_log_file=ffmpeg_log_file,
            )
        self.logger.info("Recording completed. seconds=%s output=%s", seconds, output_file)
        return output_file

    def start_capture(
        self,
        device_name: str | None = None,
        sample_rate: int | None = None,
        channels: int | None = None,
        audio_format: str | None = None,
        output_dir: Path | None = None,
    ) -> CaptureSession:
        active_session = self.state_store.load_active_session()
        if active_session and self.recorder_backend.is_process_running(active_session.pid):
            raise AlreadyRecordingError(str(active_session.output_file))
        if active_session:
            self.logger.warning("Clearing stale recording state for PID %s", active_session.pid)
            self.state_store.clear_active_session()

        effective_config = self._build_effective_config(
            device_name=device_name,
            sample_rate=sample_rate,
            channels=channels,
            output_dir=output_dir,
        )
        selected_format = ensure_supported_format(audio_format or effective_config.default_format)
        self._validate_device(effective_config)

        effective_config.output_dir.mkdir(parents=True, exist_ok=True)
        output_file = build_timestamped_output_path(effective_config.output_dir, selected_format)
        ffmpeg_log_file = effective_config.logs_dir / "ffmpeg-capture.log"

        started_process = self.recorder_backend.start_recording(
            config=effective_config,
            output_file=output_file,
            audio_format=selected_format,
            ffmpeg_log_file=ffmpeg_log_file,
        )
        session = CaptureSession(
            pid=started_process.pid,
            output_file=output_file,
            audio_format=selected_format,
            started_at=datetime.now().isoformat(timespec="seconds"),
            command=started_process.command,
            device_name=effective_config.device_name,
            ffmpeg_log_file=ffmpeg_log_file,
        )
        self.state_store.save_active_session(session)
        self.logger.info("Recording started. PID=%s output=%s", session.pid, session.output_file)
        return session

    def stop_capture(self, timeout_seconds: int | None = None) -> CaptureSession:
        active_session = self.state_store.load_active_session()
        if not active_session:
            raise NotRecordingError()

        if not self.recorder_backend.is_process_running(active_session.pid):
            self.logger.warning("Recording state exists but PID %s is not running.", active_session.pid)
            self.state_store.clear_active_session()
            raise NotRecordingError()

        effective_timeout = timeout_seconds or self.config.stop_timeout_seconds
        self.recorder_backend.stop_recording(active_session.pid, effective_timeout)
        self.state_store.clear_active_session()
        self.logger.info("Recording stopped. PID=%s", active_session.pid)
        return active_session

    def list_captures(
        self,
        output_dir: Path | None = None,
        limit: int = 20,
    ) -> tuple[CaptureSession | None, list[RecordingFile]]:
        directory = output_dir.resolve() if output_dir else self.config.output_dir
        directory.mkdir(parents=True, exist_ok=True)

        active_session = self.state_store.load_active_session()
        if active_session and not self.recorder_backend.is_process_running(active_session.pid):
            self.logger.warning("Clearing stale recording state during list for PID %s", active_session.pid)
            self.state_store.clear_active_session()
            active_session = None

        files = sorted(
            [
                path
                for path in directory.iterdir()
                if path.is_file() and path.suffix.lower() in {".wav", ".mp3"}
            ],
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )

        recordings = [
            RecordingFile(
                index=index,
                path=path,
                size_bytes=path.stat().st_size,
                size_label=human_readable_size(path.stat().st_size),
                modified_at=datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
            )
            for index, path in enumerate(files[: max(limit, 0)], start=1)
        ]
        return active_session, recordings

    def delete_capture(self, target: str, output_dir: Path | None = None) -> Path:
        _, files = self.list_captures(output_dir=output_dir, limit=500)
        if not files:
            raise RecordingNotFoundError("No recordings found to delete.")

        if target.lower() == "latest":
            selected = files[0]
        elif target.isdigit():
            index = int(target)
            selected = next((item for item in files if item.index == index), None)
            if selected is None:
                raise RecordingNotFoundError(f"Recording index not found: {target}")
        else:
            candidate = Path(target)
            selected = next((item for item in files if item.path.name == candidate.name), None)
            if selected is None:
                direct_path = candidate.expanduser().resolve()
                if direct_path.exists() and direct_path.is_file():
                    direct_path.unlink()
                    self.logger.info("Deleted recording %s", direct_path)
                    return direct_path
                raise RecordingNotFoundError(f"Recording not found: {target}")

        selected.path.unlink()
        self.logger.info("Deleted recording %s", selected.path)
        return selected.path

    def convert_capture(
        self,
        input_file: Path,
        output_file: Path | None = None,
        bitrate: str | None = None,
        overwrite: bool = False,
    ) -> Path:
        source = input_file.expanduser().resolve()
        if not source.exists():
            raise ConfigurationError(f"Input file does not exist: {source}")
        if source.suffix.lower() != ".wav":
            raise ConfigurationError(f"Only WAV input is supported for conversion. Received: {source.suffix}")

        target = output_file.expanduser().resolve() if output_file else source.with_suffix(".mp3")
        if target.exists() and not overwrite:
            raise ConfigurationError(
                f"Output file already exists: {target}. Pass --force to overwrite."
            )

        target.parent.mkdir(parents=True, exist_ok=True)
        effective_bitrate = bitrate or self.config.mp3_bitrate
        self.recorder_backend.convert_wav_to_mp3(
            config=self.config,
            input_file=source,
            output_file=target,
            bitrate=effective_bitrate,
            overwrite=overwrite,
        )
        self.logger.info("Conversion completed. source=%s target=%s", source, target)
        return target

    def list_audio_devices(self) -> list[AudioDevice]:
        capture_devices: list[str] = []
        try:
            self.recorder_backend.ensure_available(self.config.ffmpeg_path)
            capture_devices = self.recorder_backend.list_output_capture_devices(self.config)
        except ConfigurationError:
            capture_devices = []
        except Exception:
            capture_devices = []

        return self.audio_device_provider.list_audio_devices(capture_devices)

    def list_available_devices(self) -> list[str]:
        self.recorder_backend.ensure_available(self.config.ffmpeg_path)
        return self.recorder_backend.list_output_capture_devices(self.config)

    def _build_effective_config(
        self,
        device_name: str | None = None,
        sample_rate: int | None = None,
        channels: int | None = None,
        output_dir: Path | None = None,
    ) -> AppConfig:
        effective_config = self.config.with_overrides(
            device_name=device_name,
            sample_rate=sample_rate,
            channels=channels,
            output_dir=output_dir.resolve() if output_dir else None,
        )
        if not effective_config.device_name.strip():
            raise ConfigurationError(
                "No audio device is configured. Set device_name in config.json or pass --device."
            )
        return effective_config

    def _validate_device(self, config: AppConfig) -> None:
        self.recorder_backend.ensure_available(config.ffmpeg_path)
        available_devices = self.recorder_backend.list_output_capture_devices(config)
        if config.device_name in available_devices:
            return

        windows_devices = self.audio_device_provider.list_audio_devices(available_devices)
        matched = next((item for item in windows_devices if item.name == config.device_name), None)
        if matched and matched.endpoint_type == "render":
            raise LoopbackBackendUnavailableError(config.device_name)

        raise InvalidDeviceError(config.device_name, available_devices)

    @contextmanager
    def _temporary_playback_routing(self, config: AppConfig):
        if not config.auto_switch_playback:
            yield
            return

        if not config.playback_device_name.strip():
            raise ConfigurationError(
                "Playback auto-switch is enabled, but playback_device_name is empty in config.json."
            )

        if self.playback_router is None or not self.playback_router.is_available():
            raise AudioRoutingError(
                "Playback auto-switch is enabled, but the Windows playback router is unavailable."
            )

        original_device = self.playback_router.get_default_playback_device()
        if original_device is None:
            raise AudioRoutingError("Could not read the current default playback device.")

        switched = False
        try:
            if original_device.name.strip().lower() != config.playback_device_name.strip().lower():
                target = self.playback_router.set_default_playback_device(
                    device_name=config.playback_device_name
                )
                switched = True
                self.logger.info(
                    "Playback temporarily switched from %s to %s",
                    original_device.name,
                    target.name,
                )
            yield
        finally:
            if switched:
                try:
                    restored = self.playback_router.set_default_playback_device(
                        device_id=original_device.id
                    )
                    self.logger.info("Playback restored to %s", restored.name)
                except Exception as error:  # pragma: no cover - best-effort restore
                    self.logger.warning(
                        "Failed to restore playback device %s: %s",
                        original_device.name,
                        error,
                    )
