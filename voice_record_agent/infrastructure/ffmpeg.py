from __future__ import annotations

import ctypes
import logging
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from voice_record_agent.core.errors import (
    ConversionError,
    FFmpegNotFoundError,
    RecordingStartError,
    UnsupportedPlatformError,
)
from voice_record_agent.core.models import AppConfig, StartedProcess
from voice_record_agent.core.policies import ensure_supported_format


class FFmpegRecorderBackend:
    def __init__(self, logger: logging.Logger) -> None:
        self.logger = logger

    def ensure_available(self, ffmpeg_path: str) -> None:
        if shutil.which(ffmpeg_path):
            return
        if Path(ffmpeg_path).expanduser().exists():
            return
        raise FFmpegNotFoundError(ffmpeg_path)

    def list_output_capture_devices(self, config: AppConfig) -> list[str]:
        self.ensure_available(config.ffmpeg_path)

        if config.backend != "windows-dshow":
            raise UnsupportedPlatformError(
                f"Backend {config.backend!r} is not implemented yet. Windows dshow is supported today."
            )

        command = [
            config.ffmpeg_path,
            "-hide_banner",
            "-list_devices",
            "true",
            "-f",
            "dshow",
            "-i",
            "dummy",
        ]
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = f"{completed.stdout}\n{completed.stderr}"
        devices = self._parse_dshow_audio_devices(output)
        self.logger.debug("Detected audio capture devices: %s", devices)
        return devices

    def record_for_duration(
        self,
        config: AppConfig,
        output_file: Path,
        audio_format: str,
        duration_seconds: int,
        ffmpeg_log_file: Path,
    ) -> list[str]:
        ensure_supported_format(audio_format)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_log_file.parent.mkdir(parents=True, exist_ok=True)
        command = self._build_capture_command(
            config=config,
            output_file=output_file,
            audio_format=audio_format,
            duration_seconds=duration_seconds,
        )

        self.logger.info("Running bounded FFmpeg capture: %s", " ".join(command))
        with ffmpeg_log_file.open("a", encoding="utf-8") as ffmpeg_log_stream:
            completed = subprocess.run(
                command,
                check=False,
                stdin=subprocess.DEVNULL,
                stdout=ffmpeg_log_stream,
                stderr=ffmpeg_log_stream,
            )

        if completed.returncode != 0:
            log_tail = self._tail(ffmpeg_log_file)
            raise RecordingStartError(
                "FFmpeg recording failed. "
                f"Review {ffmpeg_log_file}. Last output: {log_tail}"
            )
        return command

    def start_recording(
        self,
        config: AppConfig,
        output_file: Path,
        audio_format: str,
        ffmpeg_log_file: Path,
    ) -> StartedProcess:
        ensure_supported_format(audio_format)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_log_file.parent.mkdir(parents=True, exist_ok=True)
        command = self._build_capture_command(config, output_file, audio_format)

        creation_flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

        self.logger.info("Starting FFmpeg capture: %s", " ".join(command))
        with ffmpeg_log_file.open("a", encoding="utf-8") as ffmpeg_log_stream:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=ffmpeg_log_stream,
                stderr=ffmpeg_log_stream,
                creationflags=creation_flags,
            )

        time.sleep(1.0)
        if process.poll() is not None:
            log_tail = self._tail(ffmpeg_log_file)
            raise RecordingStartError(
                "FFmpeg exited immediately after launch. "
                f"Review {ffmpeg_log_file}. Last output: {log_tail}"
            )

        return StartedProcess(pid=process.pid, command=command)

    def stop_recording(self, pid: int, timeout_seconds: int) -> None:
        if not self.is_process_running(pid):
            return

        if os.name == "nt":
            if self._send_ctrl_break(pid):
                if self._wait_for_exit(pid, timeout_seconds):
                    return

            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T"],
                check=False,
                capture_output=True,
                text=True,
            )
            if self._wait_for_exit(pid, 3):
                return

            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid), "/T"],
                check=False,
                capture_output=True,
                text=True,
            )
            if self._wait_for_exit(pid, 3):
                return

            raise RecordingStartError(f"Unable to stop FFmpeg process {pid}.")

        os.kill(pid, signal.SIGTERM)
        if not self._wait_for_exit(pid, timeout_seconds):
            raise RecordingStartError(f"Unable to stop FFmpeg process {pid}.")

    def is_process_running(self, pid: int) -> bool:
        if pid <= 0:
            return False
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True

    def convert_wav_to_mp3(
        self,
        config: AppConfig,
        input_file: Path,
        output_file: Path,
        bitrate: str,
        overwrite: bool,
    ) -> list[str]:
        self.ensure_available(config.ffmpeg_path)
        overwrite_flag = "-y" if overwrite else "-n"
        command = [
            config.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            overwrite_flag,
            "-i",
            str(input_file),
            "-codec:a",
            "libmp3lame",
            "-b:a",
            bitrate,
            "-ar",
            str(config.sample_rate),
            "-ac",
            str(config.channels),
            str(output_file),
        ]
        self.logger.info("Converting WAV to MP3: %s", " ".join(command))
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if completed.returncode != 0:
            error_output = completed.stderr.strip() or completed.stdout.strip() or "unknown FFmpeg error"
            raise ConversionError(f"MP3 conversion failed: {error_output}")
        return command

    def _build_capture_command(
        self,
        config: AppConfig,
        output_file: Path,
        audio_format: str,
        duration_seconds: int | None = None,
    ) -> list[str]:
        if config.backend != "windows-dshow":
            raise UnsupportedPlatformError(
                f"Backend {config.backend!r} is not implemented yet. Windows dshow is supported today."
            )

        command = [
            config.ffmpeg_path,
            "-hide_banner",
            "-nostats",
            "-loglevel",
            "warning",
            "-f",
            "dshow",
            "-audio_buffer_size",
            "50",
            "-channels",
            str(config.channels),
            "-sample_rate",
            str(config.sample_rate),
            "-i",
            f"audio={config.device_name}",
            "-vn",
        ]

        if duration_seconds is not None:
            command.extend(["-t", str(duration_seconds)])

        command.extend([
            "-ac",
            str(config.channels),
            "-ar",
            str(config.sample_rate),
        ])

        if audio_format == "wav":
            command.extend(["-c:a", config.wav_codec])
        elif audio_format == "mp3":
            command.extend(["-c:a", "libmp3lame", "-b:a", config.mp3_bitrate])

        command.append(str(output_file))
        return command

    def _parse_dshow_audio_devices(self, output: str) -> list[str]:
        devices: list[str] = []
        in_audio_section = False

        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line or "Alternative name" in line:
                continue

            if "DirectShow audio devices" in line:
                in_audio_section = True
                continue
            if "DirectShow video devices" in line and in_audio_section:
                in_audio_section = False
                continue

            match = re.search(r'"(.+?)"', line)
            if not match:
                continue

            if "(audio)" in line:
                devices.append(match.group(1))
                continue

            if in_audio_section and "(none)" not in line:
                devices.append(match.group(1))

        return list(dict.fromkeys(devices))

    def _wait_for_exit(self, pid: int, timeout_seconds: int) -> bool:
        deadline = time.time() + max(timeout_seconds, 1)
        while time.time() < deadline:
            if not self.is_process_running(pid):
                return True
            time.sleep(0.25)
        return not self.is_process_running(pid)

    def _send_ctrl_break(self, pid: int) -> bool:
        if os.name != "nt":
            return False

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        ctrl_break_event = 1

        kernel32.FreeConsole()
        if not kernel32.AttachConsole(pid):
            return False

        if not kernel32.SetConsoleCtrlHandler(None, True):
            kernel32.FreeConsole()
            return False

        try:
            if not kernel32.GenerateConsoleCtrlEvent(ctrl_break_event, 0):
                return False
            return True
        finally:
            kernel32.FreeConsole()
            kernel32.SetConsoleCtrlHandler(None, False)

    def _tail(self, log_file: Path, max_lines: int = 5) -> str:
        if not log_file.exists():
            return "no FFmpeg log output available"
        lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
        return " | ".join(lines[-max_lines:]) if lines else "no FFmpeg log output available"

