# converter.py
from pathlib import Path
from typing import Optional, Union, TypedDict
import subprocess
import json
import logging
import sys

from config import FFMPEG_PATH, FFPROBE_PATH, SUPPORTED_FORMATS, DEFAULT_BITRATES

logger = logging.getLogger(__name__)

if sys.platform == "win32":
    STARTUPINFO = subprocess.STARTUPINFO()
    STARTUPINFO.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    CREATIONFLAGS = subprocess.CREATE_NO_WINDOW
else:
    STARTUPINFO = None
    CREATIONFLAGS = 0


class AudioInfo(TypedDict, total=False):
    """Тип для метаданных аудио (все поля опциональны)"""
    title: Optional[str]
    artist: Optional[str]
    album: Optional[str]
    year: Optional[int]
    bitrate_kbps: Optional[int]


def get_audio_info(file_path: Union[str, Path]) -> AudioInfo:
    """Извлекает метаданные. Возвращает dict с None при ошибке."""
    path = Path(file_path)
    if not path.is_file():
        logger.error(f"Файл не найден: {path}")
        return AudioInfo()

    cmd = [
        str(FFPROBE_PATH),
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=bit_rate:format_tags=artist,title,album,date,year",
        "-of", "json",
        str(path)
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
            startupinfo=STARTUPINFO,
            creationflags=CREATIONFLAGS
        )
        data = json.loads(result.stdout)

        bitrate = None
        if streams := data.get("streams"):
            br = streams[0].get("bit_rate")
            if br and br != "N/A":
                bitrate = int(br) // 1000

        tags = data.get("format", {}).get("tags", {})

        def _get_tag(*keys: str) -> Optional[str]:
            return next((tags.get(k) for k in keys if tags.get(k)), None)

        year_str = _get_tag("date", "year")
        year = int(year_str[:4]) if year_str and year_str[:4].isdigit() else None

        return AudioInfo(
            title=_get_tag("title"),
            artist=_get_tag("artist"),
            album=_get_tag("album"),
            year=year,
            bitrate_kbps=bitrate
        )

    except subprocess.TimeoutExpired:
        logger.warning(f"Таймаут ffprobe для {path.name}")
    except json.JSONDecodeError as e:
        logger.error(f"Ошибка парсинга JSON: {e}")
    except Exception as e:
        logger.exception(f"Неожиданн    ая ошибка в get_audio_info: {e}")

    return AudioInfo()


def convert(
        input_path: Union[str, Path],
        output_format: str,
        bitrate_kbps: Optional[int] = None
) -> Path:
    """
    Конвертирует файл. Возвращает путь к результату.
    Выбрасывает исключения при ошибках (обрабатываются в GUI).
    """
    input_path = Path(input_path)
    output_format = output_format.lower()

    if not input_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {input_path}")
    if output_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Неподдерживаемый формат: {output_format}")

    output_path = input_path.with_suffix(f".{output_format}")

    # Сборка команды
    cmd = [str(FFMPEG_PATH), "-y", "-i", str(input_path), "-vn"]

    if input_path.suffix.lstrip('.').lower() == output_format and bitrate_kbps is None:
        cmd += ["-acodec", "copy"]
    else:
        if output_format == "mp3":
            br = bitrate_kbps or DEFAULT_BITRATES["mp3"]
            cmd += ["-b:a", f"{br}k", "-f", "mp3"]
        elif output_format == "ogg":
            br = bitrate_kbps or DEFAULT_BITRATES["ogg"]
            cmd += ["-b:a", f"{br}k", "-f", "ogg", "-c:a", "libvorbis"]
        elif output_format in ("flac", "wav"):
            cmd += ["-f", output_format]

    cmd.append(str(output_path))

    # Запуск с скрытием консоли
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=300,
        startupinfo=STARTUPINFO,
        creationflags=CREATIONFLAGS
    )
    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg ошибка:\n{result.stderr.strip()}")
    if not output_path.is_file():
        raise RuntimeError("Конвертация завершилась, но файл не создан")

    logger.info(f"Конвертировано: {input_path.name} → {output_path.name}")
    return output_path