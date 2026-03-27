from __future__ import annotations

import json
import shutil
import subprocess

from voice_record_agent.core.errors import AudioRoutingError
from voice_record_agent.core.models import PlaybackDevice


class WindowsPlaybackRouter:
    def __init__(self, shell: str = "pwsh") -> None:
        self.shell = shell

    def is_available(self) -> bool:
        if shutil.which(self.shell) is None:
            return False

        try:
            self._run_script(
                "Import-Module AudioDeviceCmdlets -ErrorAction Stop; "
                "Get-AudioDevice -Playback | Out-Null; "
                "'ready'"
            )
        except AudioRoutingError:
            return False
        return True

    def get_default_playback_device(self) -> PlaybackDevice | None:
        devices = self._list_playback_devices()
        return next((device for device in devices if device.is_default), None)

    def set_default_playback_device(
        self,
        *,
        device_name: str | None = None,
        device_id: str | None = None,
    ) -> PlaybackDevice:
        devices = self._list_playback_devices()

        if device_id:
            target = next((device for device in devices if device.id == device_id), None)
        elif device_name:
            normalized_name = device_name.strip().lower()
            target = next((device for device in devices if device.name.strip().lower() == normalized_name), None)
        else:
            raise AudioRoutingError("No playback device was provided for routing.")

        if target is None:
            requested = device_name or device_id or "unknown device"
            available = ", ".join(device.name for device in devices) or "none"
            raise AudioRoutingError(
                f"Playback routing target was not found: {requested}. Available playback devices: {available}"
            )

        escaped_id = target.id.replace("'", "''")
        self._run_script(
            "Import-Module AudioDeviceCmdlets -ErrorAction Stop; "
            f"Set-AudioDevice -ID '{escaped_id}' | Out-Null"
        )

        return target

    def _list_playback_devices(self) -> list[PlaybackDevice]:
        output = self._run_script(
            "Import-Module AudioDeviceCmdlets -ErrorAction Stop; "
            "Get-AudioDevice -List | ConvertTo-Json -Depth 4"
        )
        payload = json.loads(output)
        raw_devices = payload if isinstance(payload, list) else [payload]

        devices: list[PlaybackDevice] = []
        for item in raw_devices:
            if not isinstance(item, dict):
                continue
            if str(item.get("Type", "")).lower() != "playback":
                continue

            devices.append(
                PlaybackDevice(
                    id=str(item.get("ID", "")),
                    name=str(item.get("Name", "")).strip(),
                    index=int(item.get("Index", 0)),
                    is_default=bool(item.get("Default", False)),
                    is_default_communication=bool(item.get("DefaultCommunication", False)),
                )
            )

        return devices

    def _run_script(self, script: str) -> str:
        completed = subprocess.run(
            [self.shell, "-NoProfile", "-Command", script],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if completed.returncode != 0:
            details = completed.stderr.strip() or completed.stdout.strip() or "unknown PowerShell error"
            raise AudioRoutingError(
                "Windows playback routing is unavailable. "
                f"Make sure PowerShell 7 and the AudioDeviceCmdlets module are installed. Details: {details}"
            )
        return completed.stdout.strip()
