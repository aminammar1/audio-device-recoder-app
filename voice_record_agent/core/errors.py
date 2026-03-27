class CaptureError(Exception):
    """Base error for the voice capture domain."""


class ConfigurationError(CaptureError):
    """Raised when application configuration is invalid."""


class AudioRoutingError(CaptureError):
    """Raised when playback routing to the virtual cable fails."""


class FFmpegNotFoundError(CaptureError):
    """Raised when FFmpeg cannot be resolved."""

    def __init__(self, ffmpeg_path: str) -> None:
        super().__init__(
            f"FFmpeg was not found. Install FFmpeg or update ffmpeg_path. Received: {ffmpeg_path}"
        )


class InvalidDeviceError(CaptureError):
    """Raised when the requested capture device does not exist."""

    def __init__(self, device_name: str, available_devices: list[str]) -> None:
        device_list = ", ".join(available_devices) if available_devices else "none detected"
        super().__init__(
            f"Invalid device name: {device_name!r}. Available FFmpeg capture devices: {device_list}"
        )


class LoopbackBackendUnavailableError(CaptureError):
    """Raised when a playback endpoint is detected but cannot be loopback-recorded."""

    def __init__(self, device_name: str) -> None:
        super().__init__(
            f"{device_name!r} is a playback endpoint detected by Windows, but this FFmpeg build does not expose a loopback backend for recording it directly. Use a virtual audio cable, Stereo Mix, or an FFmpeg build with loopback capture support."
        )


class AlreadyRecordingError(CaptureError):
    """Raised when a recording is already active."""

    def __init__(self, output_file: str) -> None:
        super().__init__(f"A recording is already active: {output_file}")


class NotRecordingError(CaptureError):
    """Raised when stop is requested without an active recording."""

    def __init__(self) -> None:
        super().__init__("No active recording was found.")


class RecordingStartError(CaptureError):
    """Raised when FFmpeg fails to start or finish recording."""


class ConversionError(CaptureError):
    """Raised when media conversion fails."""


class UnsupportedPlatformError(CaptureError):
    """Raised for currently unsupported audio backends."""


class UnsupportedFormatError(CaptureError):
    """Raised when a requested format is not supported."""


class RecordingNotFoundError(CaptureError):
    """Raised when a target recording cannot be found."""
