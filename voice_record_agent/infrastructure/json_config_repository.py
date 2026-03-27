from __future__ import annotations

import json
from pathlib import Path

from voice_record_agent.core.errors import ConfigurationError
from voice_record_agent.core.models import AppConfig


class JsonConfigRepository:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.default_config_path = (
            project_root / "voice_record_agent" / "config" / "default_settings.json"
        )
        self.root_config_path = project_root / "config.json"

    def load(self, config_path: Path | None = None) -> AppConfig:
        default_payload = self._read_json(self.default_config_path)

        if config_path is None:
            payload = self._read_json(self.root_config_path) if self.root_config_path.exists() else {}
            base_dir = self.root_config_path.parent
        else:
            candidate = config_path.expanduser().resolve()
            if not candidate.exists():
                raise ConfigurationError(f"Config file does not exist: {candidate}")
            payload = self._read_json(candidate)
            base_dir = candidate.parent

        merged = {**default_payload, **payload}
        return AppConfig(
            backend=str(merged["backend"]),
            ffmpeg_path=str(merged["ffmpeg_path"]),
            device_name=str(merged["device_name"]),
            playback_device_name=str(merged.get("playback_device_name", "")),
            auto_switch_playback=bool(merged.get("auto_switch_playback", False)),
            sample_rate=int(merged["sample_rate"]),
            channels=int(merged["channels"]),
            default_format=str(merged["default_format"]).lower(),
            output_dir=self._resolve_path(base_dir, merged["output_dir"]),
            logs_dir=self._resolve_path(base_dir, merged["logs_dir"]),
            state_file=self._resolve_path(base_dir, merged["state_file"]),
            mp3_bitrate=str(merged["mp3_bitrate"]),
            wav_codec=str(merged["wav_codec"]),
            stop_timeout_seconds=int(merged["stop_timeout_seconds"]),
            max_record_seconds=int(merged["max_record_seconds"]),
        )

    def _read_json(self, path: Path) -> dict[str, object]:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise ConfigurationError(f"Config file not found: {path}") from error
        except json.JSONDecodeError as error:
            raise ConfigurationError(f"Invalid JSON in config file {path}: {error}") from error

    def _resolve_path(self, base_dir: Path, raw_value: object) -> Path:
        path = Path(str(raw_value)).expanduser()
        if path.is_absolute():
            return path
        return (base_dir / path).resolve()
