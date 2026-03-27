from __future__ import annotations

import json
from pathlib import Path

from voice_record_agent.core.models import CaptureSession


class JsonCaptureStateStore:
    def __init__(self, state_file: Path) -> None:
        self.state_file = state_file

    def load_active_session(self) -> CaptureSession | None:
        if not self.state_file.exists():
            return None
        payload = json.loads(self.state_file.read_text(encoding="utf-8"))
        return CaptureSession.from_dict(payload)

    def save_active_session(self, session: CaptureSession) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        temp_file = self.state_file.with_suffix(f"{self.state_file.suffix}.tmp")
        temp_file.write_text(
            json.dumps(session.to_dict(), indent=2),
            encoding="utf-8",
        )
        temp_file.replace(self.state_file)

    def clear_active_session(self) -> None:
        if self.state_file.exists():
            self.state_file.unlink()
