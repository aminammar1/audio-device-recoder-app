from __future__ import annotations

import json
import re
import subprocess

from voice_record_agent.core.models import AudioDevice


class WindowsAudioDeviceProvider:
    def list_audio_devices(self, capture_device_names: list[str]) -> list[AudioDevice]:
        payload = self._query_audio_endpoints()
        capture_names = {name.strip().lower(): name for name in capture_device_names}

        devices: list[AudioDevice] = []
        for item in payload:
            name = str(item.get("FriendlyName") or item.get("DEVPKEY_NAME") or "").strip()
            status = str(item.get("Status") or "Unknown")
            instance_id = str(item.get("InstanceId") or "")
            endpoint_type = self._infer_endpoint_type(instance_id, name)
            ffmpeg_backend = None
            note = "Detected by Windows"
            recordable = False

            if name.lower() in capture_names:
                ffmpeg_backend = "dshow"
                recordable = True
                note = "Recordable now through FFmpeg dshow"
            elif endpoint_type == "render":
                note = "Playback endpoint detected by Windows; current FFmpeg build cannot loopback-record it directly"
            elif endpoint_type == "capture":
                note = "Capture endpoint detected by Windows but not exposed to FFmpeg dshow on this PC"

            devices.append(
                AudioDevice(
                    name=name or instance_id,
                    endpoint_type=endpoint_type,
                    status=status,
                    recordable=recordable,
                    ffmpeg_backend=ffmpeg_backend,
                    note=note,
                )
            )

        devices.sort(key=lambda item: (item.endpoint_type, item.name.lower()))
        return devices

    def _query_audio_endpoints(self) -> list[dict[str, object]]:
        command = [
            "powershell",
            "-NoProfile",
            "-Command",
            (
                "Get-PnpDevice -Class AudioEndpoint | "
                "Select-Object FriendlyName, Status, InstanceId | "
                "ConvertTo-Json -Depth 3"
            ),
        ]
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        text = completed.stdout.strip()
        if not text:
            return []
        payload = json.loads(text)
        if isinstance(payload, dict):
            return [payload]
        return [item for item in payload if isinstance(item, dict)]

    def _infer_endpoint_type(self, instance_id: str, friendly_name: str) -> str:
        match = re.search(r"\{0\.0\.(\d)\.00000000\}", instance_id)
        if match:
            if match.group(1) == "0":
                return "render"
            if match.group(1) == "1":
                return "capture"

        lowered = friendly_name.lower()
        if any(token in lowered for token in ["microphone", "mic", "réseau de microphones"]):
            return "capture"
        if any(token in lowered for token in ["speaker", "haut-parleurs", "tv-monitor", "casque", "headphone"]):
            return "render"
        return "unknown"
