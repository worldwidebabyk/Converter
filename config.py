# config.py
import sys
import os
from pathlib import Path
from typing import Final

# Определение базовой директории (работает и в dev, и в .exe)
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).parent


FFMPEG_PATH: Final[Path] = BASE_DIR / "ffmpeg" / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
FFPROBE_PATH: Final[Path] = BASE_DIR / "ffmpeg" / "bin" / ("ffprobe.exe" if os.name == "nt" else "ffprobe")


SUPPORTED_FORMATS: Final[tuple] = ("mp3", "wav", "flac", "ogg")
DEFAULT_BITRATES: Final[dict] = {"mp3": 192, "ogg": 128}
APP_NAME: Final[str] = "🎵 Audio Converter"
APP_VERSION: Final[str] = "1.1.0"

def check_dependencies() -> bool:
    """Проверяет наличие ffmpeg и ffprobe."""
    return FFMPEG_PATH.is_file() and FFPROBE_PATH.is_file()