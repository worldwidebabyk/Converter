# gui.py
import sys
import os
import subprocess
import logging
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QFileDialog, QMessageBox, QFrame,
    QSizePolicy, QStackedWidget, QProgressBar
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QFont, QColor, QPainter, QPen, QKeySequence, QShortcut

from PIL import Image

# Импорт локальных модулей
from config import FFMPEG_PATH, FFPROBE_PATH, check_dependencies, SUPPORTED_FORMATS, APP_NAME
from converter import get_audio_info, convert

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)


class RoundedLabel(QLabel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setScaledContents(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(100, 100)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        w, h = rect.width(), rect.height()
        radius = min(w, h) * 0.12

        pen = QPen(QColor(0, 0, 0, 20))
        pen.setWidth(int(min(w, h) * 0.04))
        painter.setPen(pen)
        painter.setBrush(Qt.GlobalColor.white)
        painter.drawRoundedRect(rect.adjusted(4, 4, -4, -4), radius, radius)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#f8fafc"))
        painter.drawRoundedRect(rect, radius, radius)

        if self.pixmap():
            scaled = self.pixmap().scaled(
                int(w * 0.9), int(h * 0.9),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            painter.drawPixmap(rect.center() - scaled.rect().center(), scaled)
        else:
            font = QFont("Segoe UI", max(10, int(min(w, h) * 0.05)), QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor("#a0aec0"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "🖼️\nНет обложки")
        super().paintEvent(event)


class DropArea(QFrame):
    def __init__(self, parent_app=None):
        super().__init__(parent_app)
        self.app = parent_app
        self.setAcceptDrops(True)
        self.setStyleSheet("""
            QFrame {
                border: 2px dashed #cbd5e0;
                border-radius: 12px;
                background-color: #f8fafc;
            }
            QFrame:hover {
                border: 2px dashed #4a90e2;
                background-color: #ebf5ff;
            }
        """)
        layout = QVBoxLayout(self)
        self.label = QLabel("📁 Перетащите аудиофайл сюда\nили нажмите ниже")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setFont(QFont("Segoe UI", 12))
        self.label.setStyleSheet("color: #718096;")
        layout.addWidget(self.label)
        self.setFixedSize(300, 120)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setStyleSheet("""
                QFrame {
                    border: 2px dashed #4a90e2;
                    border-radius: 12px;
                    background-color: #dbeafe;
                }
            """)

    def dragLeaveEvent(self, event):
        self.setStyleSheet("""
            QFrame {
                border: 2px dashed #cbd5e0;
                border-radius: 12px;
                background-color: #f8fafc;
            }
            QFrame:hover {
                border: 2px dashed #4a90e2;
                background-color: #ebf5ff;
            }
        """)

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls and len(urls) == 1:
            path = urls[0].toLocalFile()
            if os.path.isfile(path) and self.app:
                self.app.on_file_selected(path)
        self.dragLeaveEvent(event)


class AudioConverterApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(720, 580)
        self.setMinimumSize(500, 400)

        # === Состояние приложения ===
        self.current_file: Optional[Path] = None
        self.converted_file: Optional[Path] = None
        self.cover_image_path: Optional[Path] = None
        self.current_screen: int = 0

        # Горячие клавиши
        self.fullscreen_shortcut = QShortcut(QKeySequence("F11"), self)
        self.fullscreen_shortcut.activated.connect(self.toggle_fullscreen)

        self._setup_styles()
        self._setup_ui()

        logger.info("Приложение запущено")

    def _setup_styles(self):
        self.setStyleSheet("""
            QMainWindow {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f0f4f8, stop:1 #e6eef7);
            }
            QLabel { color: #2d3748; font-family: 'Segoe UI'; }
            QPushButton {
                padding: 10px 20px; 
                border-radius: 8px; 
                font-size: 13px; 
                font-weight: 600;
                border: none;
                outline: none;
            }
            QPushButton:focus {
                outline: none;
            }
            QPushButton#primary { 
                background-color: #4a90e2; 
                color: white; 
                border: none;
                outline: none;
            }
            QPushButton#primary:hover { 
                background-color: #357abd; 
            }
            QPushButton#primary:focus {
                outline: none;
            }
            QPushButton#success { 
                background-color: #28a745; 
                color: white; 
                border: none;
                outline: none;
            }
            QPushButton#success:hover { 
                background-color: #218838; 
            }
            QPushButton#success:focus {
                outline: none;
            }
            QPushButton#secondary { 
                background-color: #e2e8f0; 
                color: #2d3748; 
                border: none;
                outline: none;
            }
            QPushButton#secondary:hover { 
                background-color: #cbd5e0; 
            }
            QPushButton#secondary:focus {
                outline: none;
            }
            QPushButton#new { 
                background-color: #6b7280; 
                color: white; 
                border: none;
                outline: none;
            }
            QPushButton#new:hover { 
                background-color: #4b5563; 
            }
            QPushButton#new:focus {
                outline: none;
            }
            QComboBox {
                padding: 8px 12px; 
                border: 1px solid #cbd5e0; 
                border-radius: 6px;
                background: white; 
                font-size: 13px;
            }
            QComboBox:focus {
                outline: none;
            }
            QFrame#card {
                background: white; 
                border-radius: 12px; 
                padding: 20px;
            }
            QProgressBar {
                border: none;
                border-radius: 4px;
                background: #e2e8f0;
                height: 6px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #4a90e2;
                border-radius: 4px;
            }
        """)

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(20, 15, 20, 15)

        title = QLabel("🎧 Audio Converter")
        title.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #1a365d;")
        main_layout.addWidget(title)

        # Стек экранов
        self.stack = QStackedWidget()
        main_layout.addWidget(self.stack)

        self.screen1 = self.create_screen1()
        self.screen2 = self.create_screen2()
        self.screen3 = self.create_screen3()

        self.stack.addWidget(self.screen1)
        self.stack.addWidget(self.screen2)
        self.stack.addWidget(self.screen3)

        # Навигация
        nav_layout = QHBoxLayout()

        self.back_btn = QPushButton("← Назад")
        self.back_btn.setObjectName("secondary")
        self.back_btn.clicked.connect(self.go_back)
        self.back_btn.hide()

        self.next_btn = QPushButton("Далее →")
        self.next_btn.setObjectName("primary")
        self.next_btn.clicked.connect(self.go_next)

        nav_layout.addWidget(self.back_btn)
        nav_layout.addStretch()
        nav_layout.addWidget(self.next_btn)
        main_layout.addLayout(nav_layout)

        # === СТАТУС-БАР КОНВЕРТАЦИИ (скрыт по умолчанию) ===
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 0)  # Бесконечная анимация
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMaximumHeight(6)
        main_layout.addWidget(self.progress_bar)

        # Инициализация
        self.current_screen = 0
        self.stack.setCurrentIndex(self.current_screen)
        self.update_nav()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def create_screen1(self):
        """Экран 1: Выбор файла"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc = QLabel("Выберите или перетащите аудиофайл")
        desc.setFont(QFont("Segoe UI", 14))
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet("color: #718096; margin-bottom: 20px;")
        layout.addWidget(desc)

        self.drop_area = DropArea(self)
        layout.addWidget(self.drop_area, alignment=Qt.AlignmentFlag.AlignCenter)

        self.select_btn = QPushButton("📁 Выбрать файл")
        self.select_btn.setObjectName("primary")
        self.select_btn.setMinimumHeight(50)
        self.select_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Medium))
        self.select_btn.clicked.connect(self.select_file)
        layout.addWidget(self.select_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        layout.addSpacing(15)

        self.status_label = QLabel("")
        self.status_label.setFont(QFont("Segoe UI", 11))
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("color: #28a745; font-weight: bold;")
        layout.addWidget(self.status_label)

        layout.addWidget(QLabel("Исходный формат:", alignment=Qt.AlignmentFlag.AlignCenter))
        self.source_label = QLabel("—")
        self.source_label.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        self.source_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.source_label)

        layout.addWidget(QLabel("Формат на выходе:", alignment=Qt.AlignmentFlag.AlignCenter))
        self.format_combo = QComboBox()
        self.format_combo.setFont(QFont("Segoe UI", 12))
        layout.addWidget(self.format_combo, alignment=Qt.AlignmentFlag.AlignCenter)

        layout.addStretch()
        return widget

    def on_file_selected(self, file_path: str):
        # Очистка старой обложки
        self._cleanup_cover()

        self.current_file = Path(file_path)
        filename = self.current_file.name
        input_ext = self.current_file.suffix.lstrip('.').lower()
        input_ext_upper = input_ext.upper()

        # Доступные форматы (все кроме текущего)
        available_formats = [f for f in SUPPORTED_FORMATS if f != input_ext]
        if not available_formats:
            available_formats = list(SUPPORTED_FORMATS)

        self.format_combo.clear()
        self.format_combo.addItems(available_formats)

        # Умный выбор формата по умолчанию
        smart_map = {"mp3": "wav", "wav": "mp3", "flac": "mp3", "ogg": "flac", "m4a": "mp3"}
        default = smart_map.get(input_ext, available_formats[0] if available_formats else "mp3")

        if default in available_formats:
            self.format_combo.setCurrentText(default)
        elif available_formats:
            self.format_combo.setCurrentIndex(0)

        self.status_label.setText(f"✅ Файл загружен: {filename}")
        self.source_label.setText(input_ext_upper)
        logger.info(f"Файл выбран: {filename}")

        # === Включаем кнопку "Далее" ===
        self.update_nav()

    def _cleanup_cover(self):
        """Безопасное удаление временного файла обложки"""
        if self.cover_image_path and self.cover_image_path.is_file():
            try:
                self.cover_image_path.unlink(missing_ok=True)
                logger.debug(f"Удалена временная обложка: {self.cover_image_path}")
            except Exception as e:
                logger.warning(f"Не удалось удалить обложку: {e}")
        self.cover_image_path = None

    def select_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите аудиофайл",
            "", "Аудио файлы (*.mp3 *.wav *.flac *.ogg *.m4a)"
        )
        if path:
            self.on_file_selected(path)

    def create_screen2(self):
        """Экран 2: Информация о треке"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        title = QLabel("ℹ️ Информация о треке")
        title.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #1a365d;")
        layout.addWidget(title)

        card = QFrame()
        card.setObjectName("card")
        card_layout = QHBoxLayout(card)

        self.cover_label = RoundedLabel()
        self.cover_label.setFixedSize(220, 220)
        card_layout.addWidget(self.cover_label)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(10)

        self.title_lbl = QLabel("Название: —")
        self.artist_lbl = QLabel("Исполнитель: —")
        self.album_lbl = QLabel("Альбом: —")
        self.year_lbl = QLabel("Год: —")
        self.bitrate_lbl = QLabel("Битрейт: —")
        self.outfmt_lbl = QLabel("Выходной формат: MP3")

        for lbl in [self.title_lbl, self.artist_lbl, self.album_lbl, self.year_lbl, self.bitrate_lbl, self.outfmt_lbl]:
            lbl.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
            lbl.setWordWrap(True)
            info_layout.addWidget(lbl)

        card_layout.addLayout(info_layout)
        layout.addWidget(card)
        layout.addStretch()
        return widget

    def create_screen3(self):
        """Экран 3: Результат"""
        widget = QWidget()
        layout = QVBoxLayout(widget)

        title = QLabel("✅ Готово!")
        title.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #28a745;")
        layout.addWidget(title)

        self.result_filename = QLabel("")
        self.result_filename.setFont(QFont("Segoe UI", 14, QFont.Weight.DemiBold))
        self.result_filename.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_filename.setWordWrap(True)
        layout.addWidget(self.result_filename)

        self.result_details = QLabel("")
        self.result_details.setFont(QFont("Segoe UI", 11, QFont.Weight.Light))
        self.result_details.setStyleSheet("color: #718096;")
        self.result_details.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.result_details)

        self.final_cover = RoundedLabel()
        self.final_cover.setFixedSize(200, 200)
        layout.addWidget(self.final_cover, alignment=Qt.AlignmentFlag.AlignCenter)

        self.open_folder_btn = QPushButton("📂 Открыть папку")
        self.open_folder_btn.setObjectName("success")
        self.open_folder_btn.setMinimumHeight(48)
        self.open_folder_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Medium))
        self.open_folder_btn.clicked.connect(self.open_folder)
        layout.addWidget(self.open_folder_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        # === НОВАЯ КНОПКА: Новая конвертация ===
        self.new_conversion_btn = QPushButton("🔄 Новая конвертация")
        self.new_conversion_btn.setObjectName("new")
        self.new_conversion_btn.setMinimumHeight(48)
        self.new_conversion_btn.setFont(QFont("Segoe UI", 13, QFont.Weight.Medium))
        self.new_conversion_btn.clicked.connect(self.start_new_conversion)
        layout.addWidget(self.new_conversion_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        layout.addStretch()
        return widget

    def load_cover(self, audio_path: Path, label_widget, size=None):
        """Извлекает и загружает обложку"""
        temp_cover = audio_path.parent / "cover_temp.jpg"

        cmd = [
            str(FFMPEG_PATH), "-i", str(audio_path),
            "-an", "-vcodec", "copy", "-f", "mjpeg", "-y", str(temp_cover)
        ]

        try:
            if sys.platform == "win32":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                creationflags = subprocess.CREATE_NO_WINDOW
            else:
                startupinfo = None
                creationflags = 0

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
                startupinfo=startupinfo,
                creationflags=creationflags
            )
            if result.returncode == 0 and temp_cover.is_file():
                img = Image.open(temp_cover)
                img = img.convert("RGB")
                if size:
                    img.thumbnail(size, Image.LANCZOS)
                else:
                    w, h = label_widget.width(), label_widget.height()
                    img.thumbnail((w * 0.9, h * 0.9), Image.LANCZOS)
                img.save(temp_cover, "JPEG", quality=95)

                pixmap = QPixmap(str(temp_cover))
                label_widget.setPixmap(pixmap)
                self.cover_image_path = temp_cover
                logger.debug(f"Обложка загружена: {temp_cover}")
                return True
        except Exception as e:
            logger.warning(f"Ошибка загрузки обложки: {e}")

        label_widget.clear()
        label_widget.setText("🖼️\nНет обложки")
        label_widget.setFont(QFont("Segoe UI", 12))
        return False

    def go_next(self):
        """Переход вперед по экранам"""
        if self.current_screen == 0:
            # Экран 1 → Экран 2
            if not self.current_file:
                QMessageBox.warning(self, "Ошибка", "Сначала выберите файл!")
                return

            output_format = self.format_combo.currentText()
            try:
                info = get_audio_info(self.current_file)
            except Exception as e:
                logger.exception("Ошибка чтения метаданных")
                QMessageBox.critical(self, "Ошибка", f"Не удалось прочитать метаданные:\n{e}")
                return

            self.title_lbl.setText(f"Название: {info['title'] or '—'}")
            self.artist_lbl.setText(f"Исполнитель: {info['artist'] or '—'}")
            self.album_lbl.setText(f"Альбом: {info['album'] or '—'}")
            self.year_lbl.setText(f"Год: {info['year'] or '—'}")
            self.bitrate_lbl.setText(f"Битрейт: {info['bitrate_kbps'] or '—'} кбит/с")
            self.outfmt_lbl.setText(f"Выходной формат: {output_format.upper()}")

            self.load_cover(self.current_file, self.cover_label)

            self.current_screen = 1
            self.stack.setCurrentIndex(self.current_screen)
            self.update_nav()

        elif self.current_screen == 1:
            # Экран 2 → Экран 3 (Конвертация)
            output_format = self.format_combo.currentText()

            # === ПОКАЗЫВАЕМ СТАТУС-БАР ===
            self.progress_bar.setVisible(True)

            # Блокируем кнопки на время конвертации
            self.next_btn.setEnabled(False)
            self.back_btn.setEnabled(False)
            self.next_btn.setText("Конвертация...")
            QApplication.processEvents()

            try:
                self.converted_file = convert(self.current_file, output_format)
                filename = self.converted_file.name
                self.result_filename.setText(f'Файл "{filename}" успешно создан!')

                info = get_audio_info(self.converted_file)
                bitrate = info.get("bitrate_kbps")
                fmt = self.converted_file.suffix.lstrip('.').upper()
                details = f"Битрейт: {bitrate} кбит/с | Формат: {fmt}" if bitrate else f"Формат: {fmt} (без потерь)"
                self.result_details.setText(details)

                self.load_cover(self.current_file, self.final_cover)

                self.current_screen = 2
                self.stack.setCurrentIndex(self.current_screen)
                self.update_nav()
                logger.info(f"Конвертация завершена: {filename}")

            except Exception as e:
                logger.exception("Ошибка конвертации")
                QMessageBox.critical(self, "Ошибка", f"Конвертация не удалась:\n{str(e)}")
            finally:
                # === СКРЫВАЕМ СТАТУС-БАР ===
                self.progress_bar.setVisible(False)
                # Возвращаем кнопки в рабочее состояние
                self.next_btn.setEnabled(True)
                self.back_btn.setEnabled(True)
                self.next_btn.setText("Конвертировать")

    def go_back(self):  
        """Переход назад по экранам"""
        if self.current_screen > 0:
            self.current_screen -= 1
            self.stack.setCurrentIndex(self.current_screen)
            self.update_nav()
            logger.debug(f"Возврат на экран {self.current_screen}")

    def start_new_conversion(self):
        """Сброс состояния и возврат на первый экран"""
        # Сброс состояния
        self.current_file = None
        self.converted_file = None
        self._cleanup_cover()

        # Очистка полей на экране 1
        self.status_label.setText("")
        self.source_label.setText("—")
        self.format_combo.clear()

        # Очистка полей на экране 2
        self.title_lbl.setText("Название: —")
        self.artist_lbl.setText("Исполнитель: —")
        self.album_lbl.setText("Альбом: —")
        self.year_lbl.setText("Год: —")
        self.bitrate_lbl.setText("Битрейт: —")
        self.outfmt_lbl.setText("Выходной формат: MP3")
        self.cover_label.clear()

        # Очистка полей на экране 3
        self.result_filename.setText("")
        self.result_details.setText("")
        self.final_cover.clear()

        # Возврат на первый экран
        self.current_screen = 0
        self.stack.setCurrentIndex(self.current_screen)
        self.update_nav()

        logger.info("Начата новая конвертация")

    def update_nav(self):
        """Обновляет состояние кнопок навигации"""
        if self.current_screen == 0:
            # Экран выбора файла
            self.back_btn.hide()
            self.next_btn.show()
            self.next_btn.setText("Далее →")
            # Включаем кнопку только если файл выбран
            self.next_btn.setEnabled(self.current_file is not None)

        elif self.current_screen == 1:
            # Экран информации
            self.back_btn.show()
            self.next_btn.show()
            self.next_btn.setText("Конвертировать")
            self.next_btn.setEnabled(True)

        elif self.current_screen == 2:
            # Экран результата
            self.back_btn.hide()
            self.next_btn.hide()

    def open_folder(self):
        """Открывает папку с готовым файлом"""
        if self.converted_file and self.converted_file.exists():
            folder = str(self.converted_file.parent)
            try:
                if sys.platform == "win32":
                    os.startfile(folder)
                else:
                    subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", folder])
            except Exception as e:
                logger.error(f"Не удалось открыть папку: {e}")
                QMessageBox.warning(self, "Ошибка", "Не удалось открыть папку.")
        else:
            QMessageBox.warning(self, "Ошибка", "Файл не найден.")

    def closeEvent(self, event):
        """Очистка ресурсов при закрытии"""
        self._cleanup_cover()
        logger.info("Приложение закрыто")
        event.accept()


if __name__ == "__main__":
    # Проверка зависимостей перед запуском
    if not check_dependencies():
        app = QApplication(sys.argv)
        QMessageBox.critical(None, "Ошибка", f"FFmpeg не найден в папке:\n{FFMPEG_PATH.parent}")
        sys.exit(1)

    app = QApplication(sys.argv)
    window = AudioConverterApp()
    window.show()
    sys.exit(app.exec())