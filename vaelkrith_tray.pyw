"""
Vaelkrith Tray — System tray icon that auto-starts with Windows.
Sits in taskbar, lets you launch Vaelkrith terminal with a click.
"""

import os
import sys
import subprocess
import shutil
import threading
from pathlib import Path

import pystray
from PIL import Image, ImageDraw, ImageFont


# ─── Config ──────────────────────────────────────────────────────────────────

SCRIPT_DIR = Path(__file__).parent.resolve()
VAELKRITH_SCRIPT = SCRIPT_DIR / "vaelkrith.py"
# Always use python.exe (not pythonw) for the terminal since it needs a console
PYTHON_EXE = str(Path(sys.executable).parent / "python.exe")
PYTHONW_EXE = str(Path(sys.executable).parent / "pythonw.exe")


# ─── Icon Generation ─────────────────────────────────────────────────────────

def create_icon_image():
    """Create a simple ⚡ icon for the tray."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Dark circle background
    draw.ellipse([2, 2, size - 2, size - 2], fill=(13, 17, 23, 255))

    # Lightning bolt (⚡) shape
    bolt_points = [
        (32, 8),   # top
        (22, 30),  # left mid
        (30, 30),  # inner left
        (26, 56),  # bottom
        (42, 28),  # right mid
        (34, 28),  # inner right
    ]
    draw.polygon(bolt_points, fill=(88, 166, 255, 255))

    return img


# ─── Terminal Launch ─────────────────────────────────────────────────────────

active_process = None


def launch_terminal():
    """Open a new Vaelkrith terminal window."""
    global active_process

    # Try Windows Terminal first (better experience)
    wt_path = shutil.which("wt")
    if wt_path:
        active_process = subprocess.Popen(
            [wt_path, "-d", str(SCRIPT_DIR), "--title", "Vaelkrith",
             "powershell", "-NoExit", "-Command",
             f"& '{PYTHON_EXE}' '{VAELKRITH_SCRIPT}'"],
        )
    else:
        # Fallback to plain PowerShell window
        active_process = subprocess.Popen(
            ["powershell", "-NoExit", "-Command",
             f"$Host.UI.RawUI.WindowTitle = 'Vaelkrith'; "
             f"cd '{SCRIPT_DIR}'; & '{PYTHON_EXE}' '{VAELKRITH_SCRIPT}'"],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )


def set_default_terminal():
    """Register Vaelkrith as the default terminal profile in Windows Terminal."""
    # This just opens settings — user can set it manually
    try:
        subprocess.Popen(["wt", "--settings"])
    except FileNotFoundError:
        pass


# ─── Startup Management ─────────────────────────────────────────────────────

STARTUP_FOLDER = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
SHORTCUT_NAME = "Vaelkrith.vbs"


def is_autostart_enabled() -> bool:
    """Check if Vaelkrith is set to auto-start."""
    return (STARTUP_FOLDER / SHORTCUT_NAME).exists()


def enable_autostart():
    """Add Vaelkrith tray to Windows startup."""
    # Use a VBS script to launch silently (no console flash)
    vbs_content = f'''Set WshShell = CreateObject("WScript.Shell")
WshShell.Run """{PYTHONW_EXE}"" ""{SCRIPT_DIR / 'vaelkrith_tray.pyw'}"" ", 0, False
'''
    shortcut_path = STARTUP_FOLDER / SHORTCUT_NAME
    shortcut_path.write_text(vbs_content)


def disable_autostart():
    """Remove Vaelkrith from Windows startup."""
    shortcut_path = STARTUP_FOLDER / SHORTCUT_NAME
    if shortcut_path.exists():
        shortcut_path.unlink()


# ─── Tray Menu ───────────────────────────────────────────────────────────────

def on_open(icon, item):
    """Open a new Vaelkrith terminal."""
    launch_terminal()


def on_autostart_toggle(icon, item):
    """Toggle auto-start on login."""
    if is_autostart_enabled():
        disable_autostart()
    else:
        enable_autostart()
    # Update menu
    icon.update_menu()


def on_quit(icon, item):
    """Quit the tray app."""
    icon.stop()


def get_menu():
    """Build the tray menu."""
    return pystray.Menu(
        pystray.MenuItem("Open Vaelkrith Terminal", on_open, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "Start with Windows",
            on_autostart_toggle,
            checked=lambda item: is_autostart_enabled(),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", on_quit),
    )


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    icon = pystray.Icon(
        name="Vaelkrith",
        icon=create_icon_image(),
        title="Vaelkrith — AI Terminal",
        menu=get_menu(),
    )

    # Auto-enable startup on first run
    if not is_autostart_enabled():
        enable_autostart()

    icon.run()


if __name__ == "__main__":
    main()
