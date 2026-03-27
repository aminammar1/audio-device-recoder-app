from __future__ import annotations

import argparse
import os
import shutil
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Sequence

from voice_record_agent.core.errors import CaptureError, FFmpegNotFoundError
from voice_record_agent.infrastructure.ffmpeg import FFmpegRecorderBackend
from voice_record_agent.infrastructure.json_config_repository import JsonConfigRepository
from voice_record_agent.infrastructure.json_state_store import JsonCaptureStateStore
from voice_record_agent.infrastructure.windows_audio import WindowsAudioDeviceProvider
from voice_record_agent.infrastructure.windows_playback_router import WindowsPlaybackRouter
from voice_record_agent.services.capture_service import CaptureService
from voice_record_agent.utils.logging import configure_logging

# ── Colour Palette ───────────────────────────────────────────────────────────
RESET       = "\033[0m"
BOLD        = "\033[1m"
DIM         = "\033[2m"
ITALIC      = "\033[3m"
UNDERLINE   = "\033[4m"

# Neon / cyberpunk palette
NEON_CYAN   = "\033[38;2;0;255;255m"
NEON_PINK   = "\033[38;2;255;0;128m"
NEON_GREEN  = "\033[38;2;0;255;128m"
NEON_PURPLE = "\033[38;2;180;100;255m"
NEON_ORANGE = "\033[38;2;255;165;0m"
NEON_BLUE   = "\033[38;2;80;140;255m"
NEON_YELLOW = "\033[38;2;255;255;100m"
NEON_RED    = "\033[38;2;255;70;70m"
SOFT_WHITE  = "\033[38;2;200;200;210m"
MID_GREY    = "\033[38;2;100;100;115m"
DARK_GREY   = "\033[38;2;60;60;70m"

# Background accents
BG_DARK     = "\033[48;2;18;18;28m"
BG_CARD     = "\033[48;2;28;28;42m"
BG_HL       = "\033[48;2;40;40;60m"
BG_NEON_G   = "\033[48;2;0;255;128m"
BG_NEON_R   = "\033[48;2;255;70;70m"

# Gradient arrays for banners
GRADIENT_GREEN = [
    "\033[38;2;0;255;120m",
    "\033[38;2;0;255;100m",
    "\033[38;2;0;240;80m",
    "\033[38;2;0;220;60m",
    "\033[38;2;0;200;40m",
    "\033[38;2;0;180;30m",
    "\033[38;2;0;160;30m",
]

GRADIENT_COOL = [
    "\033[38;2;80;200;255m",
    "\033[38;2;100;180;255m",
    "\033[38;2;140;140;255m",
    "\033[38;2;180;100;255m",
    "\033[38;2;200;80;255m",
    "\033[38;2;255;80;200m",
    "\033[38;2;255;80;160m",
    "\033[38;2;255;100;120m",
]

GRADIENT_FIRE = [
    "\033[38;2;255;60;60m",
    "\033[38;2;255;100;50m",
    "\033[38;2;255;140;40m",
    "\033[38;2;255;180;30m",
    "\033[38;2;255;210;60m",
    "\033[38;2;255;230;100m",
    "\033[38;2;255;245;150m",
]

GRADIENT_MINT = [
    "\033[38;2;0;255;180m",
    "\033[38;2;0;240;160m",
    "\033[38;2;0;220;200m",
    "\033[38;2;0;200;220m",
    "\033[38;2;0;180;240m",
    "\033[38;2;80;160;255m",
    "\033[38;2;120;140;255m",
]

# ── Box-drawing pieces ───────────────────────────────────────────────────────
TL = "\u2554"  # ╔
TR = "\u2557"  # ╗
BL = "\u255a"  # ╚
BR = "\u255d"  # ╝
H  = "\u2550"  # ═
V  = "\u2551"  # ║
TL_S = "\u256d"  # ╭
TR_S = "\u256e"  # ╮
BL_S = "\u2570"  # ╰
BR_S = "\u256f"  # ╯
H_S  = "\u2500"  # ─
V_S  = "\u2502"  # │
DOT  = "\u2022"  # •
ARROW = "\u25b6"  # ▶
BLOCK_FULL   = "\u2588"  # █
BLOCK_LIGHT  = "\u2591"  # ░
BLOCK_MED    = "\u2592"  # ▒
DIAMOND      = "\u25c6"  # ◆
CHECK        = "\u2714"  # ✔
CROSS        = "\u2718"  # ✘
STAR         = "\u2605"  # ★
CIRCLE_FULL  = "\u25cf"  # ●
CIRCLE_EMPTY = "\u25cb"  # ○
TRIANGLE     = "\u25b2"  # ▲
SPARK        = "\u2726"  # ✦

# Spinner frames
SPINNER_FRAMES = [
    f"{NEON_CYAN}{BLOCK_FULL}{BLOCK_MED}{BLOCK_LIGHT}   {RESET}",
    f"{NEON_CYAN} {BLOCK_FULL}{BLOCK_MED}{BLOCK_LIGHT}  {RESET}",
    f"{NEON_CYAN}  {BLOCK_FULL}{BLOCK_MED}{BLOCK_LIGHT} {RESET}",
    f"{NEON_CYAN}   {BLOCK_FULL}{BLOCK_MED}{BLOCK_LIGHT}{RESET}",
    f"{NEON_PURPLE}   {BLOCK_LIGHT}{BLOCK_MED}{BLOCK_FULL}{RESET}",
    f"{NEON_PURPLE}  {BLOCK_LIGHT}{BLOCK_MED}{BLOCK_FULL} {RESET}",
    f"{NEON_PURPLE} {BLOCK_LIGHT}{BLOCK_MED}{BLOCK_FULL}  {RESET}",
    f"{NEON_PURPLE}{BLOCK_LIGHT}{BLOCK_MED}{BLOCK_FULL}   {RESET}",
]

WAVE_FRAMES = ["_-~^~-_", "-~^~-_-", "~^~-_-~", "^~-_-~^", "~-_-~^~", "-_-~^~-"]

# ── ASCII Banners ────────────────────────────────────────────────────────────
HOME_BANNER = r"""
 ██╗   ██╗ ██████╗ ██╗ ██████╗███████╗
 ██║   ██║██╔═══██╗██║██╔════╝██╔════╝
 ██║   ██║██║   ██║██║██║     █████╗
 ╚██╗ ██╔╝██║   ██║██║██║     ██╔══╝
  ╚████╔╝ ╚██████╔╝██║╚██████╗███████╗
   ╚═══╝   ╚═════╝ ╚═╝ ╚═════╝╚══════╝

 ██████╗ ███████╗ ██████╗ ██████╗ ██████╗ ██████╗ ███████╗██████╗
 ██╔══██╗██╔════╝██╔════╝██╔═══██╗██╔══██╗██╔══██╗██╔════╝██╔══██╗
 ██████╔╝█████╗  ██║     ██║   ██║██████╔╝██║  ██║█████╗  ██████╔╝
 ██╔══██╗██╔══╝  ██║     ██║   ██║██╔══██╗██║  ██║██╔══╝  ██╔══██╗
 ██║  ██║███████╗╚██████╗╚██████╔╝██║  ██║██████╔╝███████╗██║  ██║
 ╚═╝  ╚═╝╚══════╝ ╚═════╝ ╚═════╝ ╚═╝  ╚═╝╚═════╝ ╚══════╝╚═╝  ╚═╝
"""

RECORD_BANNER = r"""
 ██████╗ ███████╗ ██████╗
 ██╔══██╗██╔════╝██╔════╝
 ██████╔╝█████╗  ██║
 ██╔══██╗██╔══╝  ██║
 ██║  ██║███████╗╚██████╗
 ╚═╝  ╚═╝╚══════╝ ╚═════╝
"""

SUCCESS_BANNER = r"""
 ██████╗  ██████╗ ███╗   ██╗███████╗
 ██╔══██╗██╔═══██╗████╗  ██║██╔════╝
 ██║  ██║██║   ██║██╔██╗ ██║█████╗
 ██║  ██║██║   ██║██║╚██╗██║██╔══╝
 ██████╔╝╚██████╔╝██║ ╚████║███████╗
 ╚═════╝  ╚═════╝ ╚═╝  ╚═══╝╚══════╝
"""

ERROR_BANNER = r"""
 ███████╗██████╗ ██████╗  ██████╗ ██████╗
 ██╔════╝██╔══██╗██╔══██╗██╔═══██╗██╔══██╗
 █████╗  ██████╔╝██████╔╝██║   ██║██████╔╝
 ██╔══╝  ██╔══██╗██╔══██╗██║   ██║██╔══██╗
 ███████╗██║  ██║██║  ██║╚██████╔╝██║  ██║
 ╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝ ╚═╝  ╚═╝
"""


# ── Terminal helpers ─────────────────────────────────────────────────────────

def _term_width() -> int:
    return shutil.get_terminal_size((80, 24)).columns


def _clear_terminal() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def _center(text: str, width: int | None = None) -> str:
    """Centre text accounting for ANSI escape sequences."""
    w = width or _term_width()
    visible = len(text.encode("ascii", errors="ignore").decode("ascii"))
    # Rough: strip escapes for length calc
    import re
    visible_len = len(re.sub(r"\033\[[0-9;]*m", "", text))
    pad = max(0, (w - visible_len) // 2)
    return " " * pad + text


# ── Drawing primitives ───────────────────────────────────────────────────────

def _draw_hr(color: str = MID_GREY, char: str = H_S, width: int | None = None) -> None:
    w = width or min(_term_width(), 76)
    print(f"  {color}{char * w}{RESET}")


def _draw_box_top(width: int = 72, color: str = MID_GREY) -> None:
    print(f"  {color}{TL_S}{H_S * width}{TR_S}{RESET}")


def _draw_box_bottom(width: int = 72, color: str = MID_GREY) -> None:
    print(f"  {color}{BL_S}{H_S * width}{BR_S}{RESET}")


def _draw_box_row(content: str, width: int = 72, color: str = MID_GREY) -> None:
    import re
    visible_len = len(re.sub(r"\033\[[0-9;]*m", "", content))
    pad = max(0, width - visible_len)
    print(f"  {color}{V_S}{RESET} {content}{' ' * pad}{color}{V_S}{RESET}")


def _draw_double_box_top(width: int = 72, color: str = NEON_CYAN) -> None:
    print(f"  {color}{TL}{H * width}{TR}{RESET}")


def _draw_double_box_bottom(width: int = 72, color: str = NEON_CYAN) -> None:
    print(f"  {color}{BL}{H * width}{BR}{RESET}")


def _draw_double_box_row(content: str, width: int = 72, color: str = NEON_CYAN) -> None:
    import re
    visible_len = len(re.sub(r"\033\[[0-9;]*m", "", content))
    pad = max(0, width - visible_len)
    print(f"  {color}{V}{RESET} {content}{' ' * pad}{color}{V}{RESET}")


# ── Banner renderer ──────────────────────────────────────────────────────────

def _print_gradient_banner(raw_banner: str, gradient: list[str]) -> None:
    lines = raw_banner.strip("\n").splitlines()
    for i, line in enumerate(lines):
        color = gradient[i % len(gradient)]
        print(f"  {color}{BOLD}{line}{RESET}")


def _print_home_banner() -> None:
    spider_map = [
        r"       ^.-'~~~~~'-.@       ",
        r"     ^.'           '.@     ",
        r"   $_/^   *.--.\   /.--.^\_$@  ",
        r"  $( )$^| *(    \   /    )*|^$( )$@ ",
        r"  $|_|$^|  *'-._/   \_.-'* |^$|_|$@ ",
        r"    ^\ \    /_.-._\    /@  ",
        r"     ^\ '.         .' /@   ",
        r"      ^\  '-.____.-' /@    ",
        r"       ^`-----------'@     "
    ]
    
    title_colored = [
        r"",
        r" ██╗   ██╗ ██████╗ ██╗ ██████╗███████╗",
        r" ██║   ██║██╔═══██╗██║██╔════╝██╔════╝",
        r" ██║   ██║██║   ██║██║██║     █████╗  ",
        r" ╚██╗ ██╔╝██║   ██║██║██║     ██╔══╝  ",
        r"  ╚████╔╝ ╚██████╔╝██║╚██████╗███████╗",
        r"   ╚═══╝   ╚═════╝ ╚═╝ ╚═════╝╚══════╝",
        r"",
        r""
    ]
    
    for s_line, t_line in zip(spider_map, title_colored):
        s_res = s_line.replace("^", NEON_RED).replace("$", NEON_CYAN).replace("*", SOFT_WHITE).replace("@", RESET)
        t_res = f"{NEON_GREEN}{t_line}{RESET}"
        print(f"  {BOLD}{s_res}  {t_res}")

    title_bottom = [
        r"            ██████╗ ███████╗ ██████╗ ██████╗ ██████╗ ██████╗ ███████╗██████╗",
        r"            ██╔══██╗██╔════╝██╔════╝██╔═══██╗██╔══██╗██╔══██╗██╔════╝██╔══██╗",
        r"            ██████╔╝█████╗  ██║     ██║   ██║██████╔╝██║  ██║█████╗  ██████╔╝",
        r"            ██╔══██╗██╔══╝  ██║     ██║   ██║██╔══██╗██║  ██║██╔══╝  ██╔══██╗",
        r"            ██║  ██║███████╗╚██████╗╚██████╔╝██║  ██║██████╔╝███████╗██║  ██║",
        r"            ╚═╝  ╚═╝╚══════╝ ╚═════╝ ╚═════╝ ╚═╝  ╚═╝╚═════╝ ╚══════╝╚═╝  ╚═╝"
    ]
    for b_line in title_bottom:
        print(f"      {BOLD}{NEON_GREEN}{b_line}{RESET}")


def _print_sub_header(text: str) -> None:
    now = datetime.now().strftime("%H:%M:%S")
    width = 72
    left_content = f" {NEON_CYAN}{BOLD}{DIAMOND} {text}{RESET}"
    right_content = f"{DARK_GREY}{now}{RESET}"
    import re
    left_vis = len(re.sub(r"\033\[[0-9;]*m", "", left_content))
    right_vis = len(re.sub(r"\033\[[0-9;]*m", "", right_content))
    mid_pad = max(1, width - left_vis - right_vis)
    print(f"{left_content}{' ' * mid_pad}{right_content}")
    _draw_hr(DARK_GREY)
    print()


# ── Menu card component ─────────────────────────────────────────────────────

def _draw_menu_item(key: str, label: str, hint: str = "", active: bool = False) -> None:
    key_display = f"{NEON_PINK}{BOLD}[{key}]{RESET}"
    label_display = f"{SOFT_WHITE}{label}{RESET}"
    hint_display = f"  {DARK_GREY}{hint}{RESET}" if hint else ""
    marker = f"{NEON_GREEN}{ARROW}{RESET} " if active else "  "
    print(f"    {marker}{key_display}  {label_display}{hint_display}")


# ── Info card ────────────────────────────────────────────────────────────────

def _draw_info_card(rows: list[tuple[str, str]], title: str = "", width: int = 68) -> None:
    inner = width - 2
    color = NEON_BLUE

    _draw_box_top(width, MID_GREY)
    if title:
        title_line = f"{NEON_CYAN}{BOLD}{DIAMOND} {title}{RESET}"
        _draw_box_row(title_line, inner, MID_GREY)
        _draw_box_row(f"{MID_GREY}{H_S * inner}{RESET}", inner, MID_GREY)

    for label, value in rows:
        row_content = f"  {NEON_YELLOW}{label:<20}{RESET}{SOFT_WHITE}{value}{RESET}"
        _draw_box_row(row_content, inner, MID_GREY)

    _draw_box_bottom(width, MID_GREY)


# ── Progress bar ─────────────────────────────────────────────────────────────

def _draw_progress_bar(progress: float, width: int = 50) -> str:
    filled = int(progress * width)
    empty = width - filled

    # Gradient fill
    bar_chars = []
    for i in range(filled):
        ratio = i / max(width - 1, 1)
        if ratio < 0.5:
            bar_chars.append(f"{NEON_GREEN}{BLOCK_FULL}")
        elif ratio < 0.8:
            bar_chars.append(f"{NEON_CYAN}{BLOCK_FULL}")
        else:
            bar_chars.append(f"{NEON_PURPLE}{BLOCK_FULL}")

    bar_str = "".join(bar_chars)
    empty_str = f"{DARK_GREY}{BLOCK_LIGHT * empty}"
    pct = int(progress * 100)
    return f"  {MID_GREY}{TL_S}{RESET}{bar_str}{empty_str}{RESET}{MID_GREY}{TR_S}{RESET} {NEON_YELLOW}{BOLD}{pct:>3}%{RESET}"


# ── Animated recording wave ──────────────────────────────────────────────────

def _draw_audio_wave(frame: int) -> str:
    bars = "  "
    heights = [2, 4, 6, 8, 6, 8, 10, 8, 6, 4, 6, 8, 10, 8, 6, 4, 2, 4, 6, 8]
    offset = frame % len(heights)
    for i in range(20):
        idx = (i + offset) % len(heights)
        h = heights[idx]
        if h > 7:
            bars += f"{NEON_PINK}{BLOCK_FULL}"
        elif h > 4:
            bars += f"{NEON_PURPLE}{BLOCK_MED}"
        else:
            bars += f"{NEON_BLUE}{BLOCK_LIGHT}"
    return bars + RESET


# ═══════════════════════════════════════════════════════════════════════════════
#   CLI ARGUMENT PARSER
# ═══════════════════════════════════════════════════════════════════════════════

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="voice-record-agent",
        description="Quick Windows CLI for capturing playback audio through VB-Cable.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to a JSON config file. Defaults to ./config.json.",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Console and file log level.",
    )

    commands = parser.add_subparsers(dest="command")

    record_parser = commands.add_parser("record", help="Record once and auto-save.")
    record_parser.add_argument("--seconds", type=int, default=None, help="Recording length. Default is 10 seconds.")
    record_parser.add_argument("--device", help="Override the configured capture device name.")
    record_parser.add_argument("--format", choices=["wav", "mp3"], default=None, help="Output format.")
    record_parser.add_argument("--output-dir", type=Path, help="Directory for saved recordings.")
    record_parser.set_defaults(handler=handle_record)

    list_parser = commands.add_parser("list", help="List saved recordings.")
    list_parser.add_argument("--limit", type=int, default=20, help="Max number of files to show.")
    list_parser.add_argument("--output-dir", type=Path, help="Directory to inspect instead of config output_dir.")
    list_parser.set_defaults(handler=handle_list)

    delete_parser = commands.add_parser("delete", help="Delete a saved recording.")
    delete_parser.add_argument("target", help="Use an index from `list`, `latest`, or a file name/path.")
    delete_parser.add_argument("--output-dir", type=Path, help="Directory to inspect instead of config output_dir.")
    delete_parser.set_defaults(handler=handle_delete)

    devices_parser = commands.add_parser("devices", help="List available Windows audio endpoints and FFmpeg capture support.")
    devices_parser.set_defaults(handler=handle_devices)

    menu_parser = commands.add_parser("menu", help="Open the ASCII terminal menu.")
    menu_parser.set_defaults(handler=handle_menu)

    shell_parser = commands.add_parser("shell", help="Alias for the ASCII terminal menu.")
    shell_parser.set_defaults(handler=handle_menu)

    return parser


# ═══════════════════════════════════════════════════════════════════════════════
#   SERVICE BOOTSTRAP
# ═══════════════════════════════════════════════════════════════════════════════

def bootstrap_service(config_path: Path | None, log_level: str) -> CaptureService:
    project_root = Path(__file__).resolve().parents[2]
    config_repository = JsonConfigRepository(project_root)
    config = config_repository.load(config_path)
    logger = configure_logging(config.logs_dir, level=log_level)
    recorder_backend = FFmpegRecorderBackend(logger=logger)
    audio_device_provider = WindowsAudioDeviceProvider()
    playback_router = WindowsPlaybackRouter()
    state_store = JsonCaptureStateStore(config.state_file)
    return CaptureService(
        config=config,
        recorder_backend=recorder_backend,
        audio_device_provider=audio_device_provider,
        playback_router=playback_router,
        state_store=state_store,
        logger=logger,
    )


# ═══════════════════════════════════════════════════════════════════════════════
#   COMMAND HANDLERS
# ═══════════════════════════════════════════════════════════════════════════════

def handle_record(service: CaptureService, args: argparse.Namespace) -> int:
    seconds = max(1, args.seconds or service.config.max_record_seconds)
    selected_format = args.format or service.config.default_format
    output_dir = args.output_dir

    if output_dir is None and sys.stdin.isatty():
        output_dir = _prompt_output_dir(service.config.output_dir)

    output_file = _run_record_flow(
        service,
        seconds=seconds,
        audio_format=selected_format,
        output_dir=output_dir,
        device_name=args.device,
        interactive=sys.stdin.isatty() and sys.stdout.isatty(),
    )
    print(f"  {NEON_GREEN}{CHECK} Saved:{RESET} {output_file}")
    return 0


def handle_list(service: CaptureService, args: argparse.Namespace) -> int:
    _, files = service.list_captures(output_dir=args.output_dir, limit=args.limit)
    if not files:
        print(f"  {MID_GREY}No recordings found.{RESET}")
        return 0

    for item in files:
        print(
            f"  {NEON_PINK}[{item.index}]{RESET}  "
            f"{SOFT_WHITE}{item.path.name}{RESET}  "
            f"{MID_GREY}{item.size_label}  {item.modified_at}{RESET}"
        )
    return 0


def handle_delete(service: CaptureService, args: argparse.Namespace) -> int:
    deleted = service.delete_capture(target=args.target, output_dir=args.output_dir)
    print(f"  {NEON_GREEN}{CHECK} Deleted:{RESET} {deleted}")
    return 0


def handle_devices(service: CaptureService, args: argparse.Namespace) -> int:
    del args
    devices = service.list_audio_devices()
    if not devices:
        print(f"  {MID_GREY}No Windows audio endpoints found.{RESET}")
        return 0

    for index, device in enumerate(devices, start=1):
        flag = f"{NEON_GREEN}recordable{RESET}" if device.recordable else f"{MID_GREY}detected{RESET}"
        backend = device.ffmpeg_backend or "-"
        print(f"  {NEON_PINK}[{index}]{RESET} {SOFT_WHITE}{device.name}{RESET}")
        print(f"       {NEON_YELLOW}type{RESET}={device.endpoint_type}  {NEON_YELLOW}state{RESET}={flag}  {NEON_YELLOW}note{RESET}={device.note}")
    return 0


def handle_menu(service: CaptureService, args: argparse.Namespace) -> int:
    del args
    return run_ascii_menu(service)


# ═══════════════════════════════════════════════════════════════════════════════
#   MAIN INTERACTIVE MENU
# ═══════════════════════════════════════════════════════════════════════════════

def run_ascii_menu(service: CaptureService) -> int:
    while True:
        _clear_terminal()
        print()
        _print_home_banner()
        print()
        _print_sub_header("Audio Capture Agent  //  Test-Purpose Tool")
        print()

        # System status card
        ffmpeg_status = _ffmpeg_status_text(service)
        _draw_info_card(
            title="System Status",
            rows=[
                ("Capture Device", service.config.device_name or "not configured"),
                ("Playback Route", service.config.playback_device_name or "disabled"),
                ("Output Folder", str(service.config.output_dir)),
                ("FFmpeg", ffmpeg_status),
                ("Max Duration", f"{service.config.max_record_seconds}s"),
                ("Default Format", service.config.default_format.upper()),
            ],
        )

        print()
        _draw_hr(DARK_GREY, char=H_S, width=70)
        print()

        # Menu items
        _draw_menu_item("1", "Record Now", f"auto {service.config.max_record_seconds}s capture")
        print()
        _draw_menu_item("2", "Record Custom", "choose duration")
        print()
        _draw_menu_item("3", "List Recordings", "browse saved files")
        print()
        _draw_menu_item("4", "Delete Recording", "remove a capture")
        print()
        _draw_menu_item("5", "Show Devices", "audio endpoints")
        print()
        _draw_menu_item("6", "Exit", "close the agent")
        print()
        _draw_hr(DARK_GREY, char=H_S, width=70)
        print()

        choice = input(f"  {NEON_GREEN}{BOLD}{ARROW} Select an action {RESET}{NEON_CYAN}{BOLD}> {RESET}").strip().lower()
        try:
            if choice in {"1", "record", "r"}:
                output_dir = _prompt_output_dir(service.config.output_dir)
                _run_record_flow(
                    service,
                    seconds=service.config.max_record_seconds,
                    audio_format=service.config.default_format,
                    output_dir=output_dir,
                    interactive=True,
                )
                _pause()
            elif choice in {"2", "custom", "c"}:
                seconds = _prompt_seconds(service.config.max_record_seconds)
                output_dir = _prompt_output_dir(service.config.output_dir)
                _run_record_flow(
                    service,
                    seconds=seconds,
                    audio_format=service.config.default_format,
                    output_dir=output_dir,
                    interactive=True,
                )
                _pause()
            elif choice in {"3", "list", "l"}:
                _show_recordings(service)
            elif choice in {"4", "delete", "d"}:
                _delete_recording(service)
            elif choice in {"5", "devices"}:
                _show_devices(service)
            elif choice in {"6", "exit", "quit", "q"}:
                _clear_terminal()
                print()
                print(f"  {NEON_CYAN}{BOLD}{DIAMOND} Voice Recorder Agent terminated.{RESET}")
                print(f"  {DARK_GREY}Session closed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}{RESET}")
                print()
                return 0
        except CaptureError as error:
            _print_error(error)


# ═══════════════════════════════════════════════════════════════════════════════
#   RECORDING FLOW
# ═══════════════════════════════════════════════════════════════════════════════

def _run_record_flow(
    service: CaptureService,
    *,
    seconds: int,
    audio_format: str,
    output_dir: Path | None,
    device_name: str | None = None,
    interactive: bool,
) -> Path:
    if not interactive:
        return service.record_once(
            device_name=device_name,
            audio_format=audio_format,
            output_dir=output_dir,
            duration_seconds=seconds,
        )

    result: dict[str, object] = {}

    def worker() -> None:
        try:
            result["path"] = service.record_once(
                device_name=device_name,
                audio_format=audio_format,
                output_dir=output_dir,
                duration_seconds=seconds,
            )
        except Exception as error:
            result["error"] = error

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    start = time.monotonic()
    frame_counter = 0

    while thread.is_alive():
        elapsed = min(time.monotonic() - start, seconds)
        remaining = max(0, seconds - int(elapsed))
        _draw_recording_screen(
            service=service,
            seconds=seconds,
            remaining=remaining,
            audio_format=audio_format,
            output_dir=output_dir or service.config.output_dir,
            device_name=device_name or service.config.device_name,
            progress=elapsed / max(seconds, 1),
            frame=frame_counter,
        )
        frame_counter += 1
        time.sleep(0.1)

    thread.join()
    error = result.get("error")
    if isinstance(error, Exception):
        raise error

    output_file = result.get("path")
    if not isinstance(output_file, Path):
        raise CaptureError("Recording finished, but no output file was returned.")

    _clear_terminal()
    print()
    _print_gradient_banner(SUCCESS_BANNER, GRADIENT_GREEN)
    print()
    _draw_double_box_top(70, NEON_GREEN)
    _draw_double_box_row(f"  {NEON_GREEN}{CHECK} CAPTURE COMPLETE{RESET}", 68, NEON_GREEN)
    _draw_double_box_row(f"  {NEON_YELLOW}File{RESET}    {SOFT_WHITE}{output_file.name}{RESET}", 68, NEON_GREEN)
    _draw_double_box_row(f"  {NEON_YELLOW}Path{RESET}    {SOFT_WHITE}{output_file}{RESET}", 68, NEON_GREEN)
    _draw_double_box_row(f"  {NEON_YELLOW}Folder{RESET}  {SOFT_WHITE}{output_file.parent}{RESET}", 68, NEON_GREEN)
    _draw_double_box_bottom(70, NEON_GREEN)
    print()
    return output_file


def _draw_recording_screen(
    *,
    service: CaptureService,
    seconds: int,
    remaining: int,
    audio_format: str,
    output_dir: Path,
    device_name: str,
    progress: float,
    frame: int,
) -> None:
    _clear_terminal()
    print()
    _print_gradient_banner(RECORD_BANNER, GRADIENT_GREEN)
    print()

    # Live recording status
    spinner = SPINNER_FRAMES[frame % len(SPINNER_FRAMES)]
    wave = _draw_audio_wave(frame)

    _draw_double_box_top(70, NEON_RED)
    _draw_double_box_row(
        f"  {NEON_RED}{BOLD}{CIRCLE_FULL} RECORDING IN PROGRESS{RESET}   {spinner}",
        68, NEON_RED,
    )
    _draw_double_box_row("", 68, NEON_RED)
    _draw_double_box_row(
        f"  {NEON_YELLOW}Playback Route{RESET}   {SOFT_WHITE}{service.config.playback_device_name or 'disabled'}{RESET}",
        68, NEON_RED,
    )
    _draw_double_box_row(
        f"  {NEON_YELLOW}Capture Device{RESET}   {SOFT_WHITE}{device_name}{RESET}",
        68, NEON_RED,
    )
    _draw_double_box_row(
        f"  {NEON_YELLOW}Save Folder{RESET}      {SOFT_WHITE}{output_dir}{RESET}",
        68, NEON_RED,
    )
    _draw_double_box_row(
        f"  {NEON_YELLOW}Format{RESET}           {SOFT_WHITE}{audio_format.upper()}{RESET}",
        68, NEON_RED,
    )
    _draw_double_box_row("", 68, NEON_RED)
    _draw_double_box_row(f"  {wave}", 68, NEON_RED)
    _draw_double_box_row("", 68, NEON_RED)

    # Progress bar
    bar_line = _draw_progress_bar(progress, width=52)
    _draw_double_box_row(f"{bar_line}", 68, NEON_RED)
    _draw_double_box_row("", 68, NEON_RED)

    # Timer
    elapsed_s = seconds - remaining
    timer_display = (
        f"  {NEON_CYAN}{BOLD}{elapsed_s:02d}s{RESET}"
        f" {MID_GREY}/{RESET}"
        f" {NEON_YELLOW}{BOLD}{seconds:02d}s{RESET}"
        f"     {SOFT_WHITE}{remaining:02d}s remaining{RESET}"
    )
    _draw_double_box_row(timer_display, 68, NEON_RED)
    _draw_double_box_bottom(70, NEON_RED)

    print()
    print(f"  {DARK_GREY}{ITALIC}Keep your browser or app audio playing while this runs.{RESET}")
    print(f"  {DARK_GREY}{ITALIC}Your previous playback device will be restored after capture.{RESET}")


# ═══════════════════════════════════════════════════════════════════════════════
#   SUB-SCREENS
# ═══════════════════════════════════════════════════════════════════════════════

def _show_recordings(service: CaptureService) -> None:
    _clear_terminal()
    print()
    _print_home_banner()
    print()
    _print_sub_header("Saved Recordings")
    print()

    _, files = service.list_captures(limit=50)
    if not files:
        print(f"    {MID_GREY}{CIRCLE_EMPTY} No recordings found.{RESET}")
        print()
        _pause()
        return

    # Table header
    print(f"    {DARK_GREY}{H_S * 66}{RESET}")
    print(
        f"    {NEON_CYAN}{BOLD}{'#':<5}{'Filename':<35}{'Size':<12}{'Modified'}{RESET}"
    )
    print(f"    {DARK_GREY}{H_S * 66}{RESET}")

    for item in files:
        idx_str = f"{NEON_PINK}{item.index:<5}{RESET}"
        name_str = f"{SOFT_WHITE}{item.path.name:<35}{RESET}"
        size_str = f"{MID_GREY}{item.size_label:<12}{RESET}"
        mod_str = f"{DARK_GREY}{item.modified_at}{RESET}"
        print(f"    {idx_str}{name_str}{size_str}{mod_str}")

    print(f"    {DARK_GREY}{H_S * 66}{RESET}")
    print()
    _pause()


def _delete_recording(service: CaptureService) -> None:
    _clear_terminal()
    print()
    _print_home_banner()
    print()
    _print_sub_header("Delete Recording")
    print()

    _, files = service.list_captures(limit=50)
    if not files:
        print(f"    {MID_GREY}{CIRCLE_EMPTY} No recordings found.{RESET}")
        print()
        _pause()
        return

    for item in files:
        print(
            f"    {NEON_PINK}[{item.index}]{RESET}  "
            f"{SOFT_WHITE}{item.path.name}{RESET}  "
            f"{MID_GREY}{item.size_label}{RESET}"
        )

    print()
    _draw_hr(DARK_GREY, char=H_S, width=60)
    print()
    target = input(
        f"  {NEON_GREEN}{BOLD}{ARROW} Enter index, file name, or 'latest' {RESET}"
        f"{NEON_CYAN}{BOLD}> {RESET}"
    ).strip()
    if not target:
        return

    deleted = service.delete_capture(target=target)
    print()
    print(f"  {NEON_GREEN}{CHECK} Deleted:{RESET} {SOFT_WHITE}{deleted}{RESET}")
    _pause()


def _show_devices(service: CaptureService) -> None:
    _clear_terminal()
    print()
    _print_home_banner()
    print()
    _print_sub_header("Windows Audio Devices")
    print()

    devices = service.list_audio_devices()
    if not devices:
        print(f"    {MID_GREY}{CIRCLE_EMPTY} No Windows audio endpoints found.{RESET}")
        print()
        _pause()
        return

    for index, device in enumerate(devices, start=1):
        if device.recordable:
            state_badge = f"{NEON_GREEN}{BOLD}{CHECK} recordable{RESET}"
        else:
            state_badge = f"{MID_GREY}{CIRCLE_EMPTY} detected{RESET}"

        print(f"    {NEON_PINK}{BOLD}[{index}]{RESET}  {SOFT_WHITE}{device.name}{RESET}")
        print(
            f"         {NEON_YELLOW}type{RESET} {device.endpoint_type}   "
            f"{state_badge}   "
            f"{DARK_GREY}{device.note}{RESET}"
        )
        print()

    _draw_hr(DARK_GREY, char=H_S, width=60)
    print()
    _pause()


# ═══════════════════════════════════════════════════════════════════════════════
#   PROMPTS & HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _prompt_output_dir(default_dir: Path) -> Path:
    print()
    raw_value = input(
        f"  {NEON_GREEN}{BOLD}{ARROW} Save folder{RESET} "
        f"{MID_GREY}[{default_dir}]{RESET} "
        f"{NEON_CYAN}{BOLD}> {RESET}"
    ).strip()
    target = Path(raw_value).expanduser() if raw_value else default_dir
    return target.resolve()


def _prompt_seconds(default_seconds: int) -> int:
    print()
    raw_value = input(
        f"  {NEON_GREEN}{BOLD}{ARROW} Duration (seconds){RESET} "
        f"{MID_GREY}[{default_seconds}]{RESET} "
        f"{NEON_CYAN}{BOLD}> {RESET}"
    ).strip()
    if not raw_value:
        return default_seconds
    try:
        seconds = int(raw_value)
    except ValueError as error:
        raise CaptureError("Recording length must be a whole number.") from error
    if seconds <= 0:
        raise CaptureError("Recording length must be greater than zero.")
    return seconds


def _ffmpeg_status_text(service: CaptureService) -> str:
    try:
        service.recorder_backend.ensure_available(service.config.ffmpeg_path)
        return f"{NEON_GREEN}{BOLD}{CHECK} ready{RESET}"
    except FFmpegNotFoundError:
        return f"{NEON_RED}{BOLD}{CROSS} missing{RESET}"


def _print_error(error: Exception) -> None:
    _clear_terminal()
    print()
    _print_gradient_banner(ERROR_BANNER, GRADIENT_GREEN)
    print()
    _draw_double_box_top(70, NEON_RED)
    _draw_double_box_row(f"  {NEON_RED}{BOLD}{CROSS} Something went wrong{RESET}", 68, NEON_RED)
    _draw_double_box_row("", 68, NEON_RED)
    _draw_double_box_row(f"  {SOFT_WHITE}{error}{RESET}", 68, NEON_RED)
    _draw_double_box_bottom(70, NEON_RED)
    print()
    _pause()


def _pause() -> None:
    input(f"  {DARK_GREY}{ITALIC}Press Enter to continue...{RESET}")


# ═══════════════════════════════════════════════════════════════════════════════
#   ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def main(argv: Sequence[str] | None = None) -> int:
    # Enable ANSI on Windows
    if os.name == "nt":
        os.system("")

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        service = bootstrap_service(args.config, args.log_level)

        if hasattr(args, "handler"):
            return args.handler(service, args)

        if sys.stdin.isatty() and argv is None:
            return handle_menu(service, argparse.Namespace())

        parser.print_help()
        return 1
    except CaptureError as error:
        print(f"{NEON_RED}{BOLD}Error:{RESET} {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(f"\n  {NEON_YELLOW}Interrupted.{RESET}", file=sys.stderr)
        return 130
