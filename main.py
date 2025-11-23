import sys
import struct
import math
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QFileDialog,
    QScrollArea,
    QFrame,
    QSpinBox,
    QMessageBox,
    QToolBar,
    QStatusBar,
    QDockWidget,
    QListWidget,
)
from PyQt6.QtCore import Qt, QTimer, QSize, QRect, QPoint
from PyQt6.QtGui import QPainter, QColor, QPen, QAction, QIcon, QKeySequence


# === ЛОГИКА ФОРМАТА BPIX ===
class BpixData:
    def __init__(self):
        self.width = 16
        self.height = 16
        self.frames = []  # Список списков (каждый список - массив 0 и 1)
        self.add_empty_frame()

    def add_empty_frame(self):
        self.frames.append([0] * (self.width * self.height))

    def copy_frame(self, index):
        if 0 <= index < len(self.frames):
            self.frames.insert(index + 1, self.frames[index][:])

    def delete_frame(self, index):
        if len(self.frames) > 1 and 0 <= index < len(self.frames):
            self.frames.pop(index)

    def resize(self, w, h):
        # При изменении размера старая картинка стирается (простой вариант)
        self.width = w
        self.height = h
        self.frames = [[0] * (w * h)]

    def load_from_bytes(self, data):
        if len(data) < 3:
            raise ValueError("File too short")

        width = data[0]
        frame_count = data[1]

        if width == 0:
            width = 1
        if frame_count == 0:
            frame_count = 1

        total_bits = (len(data) - 2) * 8
        bits_per_frame = total_bits // frame_count
        height = bits_per_frame // width

        if height == 0:
            height = 1

        self.width = width
        self.height = height
        self.frames = []

        byte_idx = 2
        bit_pos = (
            0  # 0..7 (7 - старший, 0 - младший, в твоем формате мы читаем от старшего)
        )

        for _ in range(frame_count):
            frame_pixels = []
            for _ in range(width * height):
                if byte_idx >= len(data):
                    frame_pixels.append(0)
                    continue

                byte_val = data[byte_idx]
                # Твоя логика: 2^(7 - position)
                mask = 1 << (7 - bit_pos)
                bit = 1 if (byte_val & mask) else 0
                frame_pixels.append(bit)

                bit_pos += 1
                if bit_pos > 7:
                    bit_pos = 0
                    byte_idx += 1
            self.frames.append(frame_pixels)

    def save_to_bytes(self):
        # Header
        # Ограничение формата 255
        w = min(self.width, 255)
        fc = min(len(self.frames), 255)

        output = bytearray()
        output.append(w)
        output.append(fc)

        current_byte = 0
        bit_pos = 0

        # Packing bits
        for f in range(fc):
            # Если кадр больше чем w*h (из-за ресайза), обрезаем, если меньше - дополняем
            pixels = self.frames[f]
            target_len = self.width * self.height

            # Safe access logic
            for i in range(target_len):
                val = pixels[i] if i < len(pixels) else 0

                if val == 1:
                    current_byte |= 1 << (7 - bit_pos)

                bit_pos += 1
                if bit_pos > 7:
                    output.append(current_byte)
                    current_byte = 0
                    bit_pos = 0

        # Flush last byte
        if bit_pos > 0:
            output.append(current_byte)

        return output


# === ВИДЖЕТ РИСОВАНИЯ ===
class EditorCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = None
        self.current_frame_idx = 0
        self.scale = 20
        self.show_grid = True
        self.drawing_val = 1  # 1 = draw, 0 = erase
        self.setMouseTracking(True)
        self.offset_x = 0
        self.offset_y = 0

    def set_data(self, bpix_data):
        self.data = bpix_data
        self.center_canvas()
        self.update()

    def center_canvas(self):
        if not self.data:
            return
        w = self.width()
        h = self.height()
        content_w = self.data.width * self.scale
        content_h = self.data.height * self.scale
        self.offset_x = (w - content_w) // 2
        self.offset_y = (h - content_h) // 2

    def paintEvent(self, event):
        if not self.data:
            return
        painter = QPainter(self)

        # Фон области рисования
        painter.fillRect(self.rect(), QColor("#2b2b2b"))

        # Рисуем само изображение
        pixels = self.data.frames[self.current_frame_idx]

        start_x = self.offset_x
        start_y = self.offset_y

        # Черный фон подложка
        painter.fillRect(
            start_x,
            start_y,
            self.data.width * self.scale,
            self.data.height * self.scale,
            QColor("black"),
        )

        painter.setPen(Qt.PenStyle.NoPen)

        white_color = QColor("white")

        # Рисуем пиксели
        for y in range(self.data.height):
            for x in range(self.data.width):
                idx = y * self.data.width + x
                if idx < len(pixels) and pixels[idx] == 1:
                    painter.setBrush(white_color)
                    painter.drawRect(
                        start_x + x * self.scale,
                        start_y + y * self.scale,
                        self.scale,
                        self.scale,
                    )

        # Сетка
        if self.show_grid and self.scale > 4:
            pen = QPen(QColor(60, 60, 60))
            pen.setWidth(1)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            # Вертикальные
            for x in range(self.data.width + 1):
                painter.drawLine(
                    start_x + x * self.scale,
                    start_y,
                    start_x + x * self.scale,
                    start_y + self.data.height * self.scale,
                )
            # Горизонтальные
            for y in range(self.data.height + 1):
                painter.drawLine(
                    start_x,
                    start_y + y * self.scale,
                    start_x + self.data.width * self.scale,
                    start_y + y * self.scale,
                )

        # Рамка вокруг
        pen = QPen(QColor("#4a90e2"))  # Синяя рамка
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawRect(
            start_x,
            start_y,
            self.data.width * self.scale,
            self.data.height * self.scale,
        )

    def mousePressEvent(self, event):
        if not self.data:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.drawing_val = 1
        elif event.button() == Qt.MouseButton.RightButton:
            self.drawing_val = 0
        self._modify_pixel(event.pos())

    def mouseMoveEvent(self, event):
        if not self.data:
            return
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.drawing_val = 1
            self._modify_pixel(event.pos())
        elif event.buttons() & Qt.MouseButton.RightButton:
            self.drawing_val = 0
            self._modify_pixel(event.pos())

    def _modify_pixel(self, pos):
        # Перевод координат мыши в координаты сетки
        local_x = pos.x() - self.offset_x
        local_y = pos.y() - self.offset_y

        gx = local_x // self.scale
        gy = local_y // self.scale

        if 0 <= gx < self.data.width and 0 <= gy < self.data.height:
            idx = gy * self.data.width + gx
            pixels = self.data.frames[self.current_frame_idx]
            if idx < len(pixels):
                if pixels[idx] != self.drawing_val:
                    pixels[idx] = self.drawing_val
                    self.update()

    def wheelEvent(self, event):
        # Зум
        delta = event.angleDelta().y()
        if delta > 0:
            self.scale = min(100, self.scale + 2)
        else:
            self.scale = max(1, self.scale - 2)
        self.center_canvas()
        self.update()


# === ГЛАВНОЕ ОКНО ===
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BPIX Studio")
        self.resize(1000, 700)

        self.current_file = None
        self.bpix = BpixData()

        # Таймер анимации
        self.timer = QTimer()
        self.timer.timeout.connect(self.next_frame)
        self.is_playing = False
        self.fps = 10

        self.init_ui()

        # Проверка аргументов командной строки (для открытия файла через ОС)
        if len(sys.argv) > 1:
            file_path = sys.argv[1]
            if file_path.endswith(".bpix"):
                self.load_file(file_path)

    def init_ui(self):
        # Основной виджет
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)

        # Холст (Слева)
        self.canvas = EditorCanvas()
        self.canvas.set_data(self.bpix)
        main_layout.addWidget(self.canvas, stretch=4)

        # Панель управления (Справа)
        controls = QFrame()
        controls.setFixedWidth(250)
        controls.setStyleSheet("background-color: #333; color: white;")
        controls_layout = QVBoxLayout(controls)
        main_layout.addWidget(controls)

        # --- Инфо ---
        lbl_title = QLabel("BPIX EDITOR")
        lbl_title.setStyleSheet("font-weight: bold; font-size: 16px; color: #4a90e2;")
        controls_layout.addWidget(lbl_title)

        self.lbl_size = QLabel(f"Size: {self.bpix.width}x{self.bpix.height}")
        controls_layout.addWidget(self.lbl_size)

        self.lbl_frame = QLabel("Frame: 1/1")
        controls_layout.addWidget(self.lbl_frame)

        # --- Анимация ---
        controls_layout.addSpacing(20)
        controls_layout.addWidget(QLabel("Animation:"))

        btn_layout = QHBoxLayout()
        self.btn_play = QPushButton("Play")
        self.btn_play.clicked.connect(self.toggle_play)
        btn_layout.addWidget(self.btn_play)
        controls_layout.addLayout(btn_layout)

        fps_layout = QHBoxLayout()
        fps_layout.addWidget(QLabel("FPS:"))
        self.spin_fps = QSpinBox()
        self.spin_fps.setRange(1, 60)
        self.spin_fps.setValue(10)
        self.spin_fps.valueChanged.connect(self.change_fps)
        self.spin_fps.setStyleSheet("color: black; background: white;")
        fps_layout.addWidget(self.spin_fps)
        controls_layout.addLayout(fps_layout)

        # --- Кадры ---
        controls_layout.addSpacing(20)
        controls_layout.addWidget(QLabel("Frames Ops:"))

        btn_add = QPushButton("New Frame (Copy)")
        btn_add.clicked.connect(self.add_frame)
        controls_layout.addWidget(btn_add)

        btn_del = QPushButton("Delete Frame")
        btn_del.setStyleSheet("background-color: #d32f2f;")
        btn_del.clicked.connect(self.del_frame)
        controls_layout.addWidget(btn_del)

        nav_layout = QHBoxLayout()
        btn_prev = QPushButton("<")
        btn_prev.clicked.connect(self.prev_frame)
        btn_next = QPushButton(">")
        btn_next.clicked.connect(self.next_frame_manual)
        nav_layout.addWidget(btn_prev)
        nav_layout.addWidget(btn_next)
        controls_layout.addLayout(nav_layout)

        # --- Настройки вида ---
        controls_layout.addSpacing(20)
        self.cb_grid = QPushButton("Toggle Grid")
        self.cb_grid.setCheckable(True)
        self.cb_grid.setChecked(True)
        self.cb_grid.clicked.connect(self.toggle_grid)
        controls_layout.addWidget(self.cb_grid)

        controls_layout.addStretch()

        # Меню
        menubar = self.menuBar()
        file_menu = menubar.addMenu("File")

        new_action = QAction("New...", self)
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self.new_file_dialog)
        file_menu.addAction(new_action)

        open_action = QAction("Open", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_file_dialog)
        file_menu.addAction(open_action)

        save_action = QAction("Save", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.save_file)
        file_menu.addAction(save_action)

        save_as_action = QAction("Save As...", self)
        save_as_action.triggered.connect(self.save_file_as)
        file_menu.addAction(save_as_action)

    # === ЛОГИКА UI ===

    def update_ui_info(self):
        self.lbl_size.setText(f"Size: {self.bpix.width}x{self.bpix.height}")
        self.lbl_frame.setText(
            f"Frame: {self.canvas.current_frame_idx + 1}/{len(self.bpix.frames)}"
        )

    def toggle_grid(self):
        self.canvas.show_grid = self.cb_grid.isChecked()
        self.canvas.update()

    def toggle_play(self):
        self.is_playing = not self.is_playing
        if self.is_playing:
            self.btn_play.setText("Pause")
            self.timer.start(int(1000 / self.fps))
        else:
            self.btn_play.setText("Play")
            self.timer.stop()

    def change_fps(self, val):
        self.fps = val
        if self.is_playing:
            self.timer.start(int(1000 / self.fps))

    def next_frame(self):
        idx = self.canvas.current_frame_idx + 1
        if idx >= len(self.bpix.frames):
            idx = 0
        self.canvas.current_frame_idx = idx
        self.update_ui_info()
        self.canvas.update()

    def next_frame_manual(self):
        self.is_playing = False
        self.btn_play.setText("Play")
        self.timer.stop()
        self.next_frame()

    def prev_frame(self):
        self.is_playing = False
        self.btn_play.setText("Play")
        self.timer.stop()
        idx = self.canvas.current_frame_idx - 1
        if idx < 0:
            idx = len(self.bpix.frames) - 1
        self.canvas.current_frame_idx = idx
        self.update_ui_info()
        self.canvas.update()

    def add_frame(self):
        self.bpix.copy_frame(self.canvas.current_frame_idx)
        self.canvas.current_frame_idx += 1
        self.update_ui_info()
        self.canvas.update()

    def del_frame(self):
        if len(self.bpix.frames) <= 1:
            QMessageBox.warning(self, "Error", "Cannot delete the last frame!")
            return

        old_idx = self.canvas.current_frame_idx
        self.bpix.delete_frame(old_idx)

        if self.canvas.current_frame_idx >= len(self.bpix.frames):
            self.canvas.current_frame_idx = len(self.bpix.frames) - 1

        self.update_ui_info()
        self.canvas.update()

    # === ФАЙЛЫ ===

    def new_file_dialog(self):
        # Простой диалог создания (через InputDialog нельзя 2 числа, сделаем кодом упрощенно)
        from PyQt6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox

        d = QDialog(self)
        d.setWindowTitle("New Image")
        layout = QFormLayout(d)
        sb_w = QSpinBox()
        sb_w.setRange(1, 255)
        sb_w.setValue(16)
        sb_h = QSpinBox()
        sb_h.setRange(1, 255)
        sb_h.setValue(16)
        layout.addRow("Width:", sb_w)
        layout.addRow("Height:", sb_h)
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(d.accept)
        btns.rejected.connect(d.reject)
        layout.addWidget(btns)

        if d.exec():
            self.bpix = BpixData()
            self.bpix.resize(sb_w.value(), sb_h.value())
            self.canvas.set_data(self.bpix)
            self.canvas.current_frame_idx = 0
            self.current_file = None
            self.update_ui_info()
            self.setWindowTitle("BPIX Studio - Untitled")

    def save_file(self):
        if self.current_file:
            self._write_to_disk(self.current_file)
        else:
            self.save_file_as()

    def save_file_as(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save BPIX", "", "BPIX Files (*.bpix)"
        )
        if path:
            if not path.endswith(".bpix"):
                path += ".bpix"
            self.current_file = path
            self._write_to_disk(path)

    def _write_to_disk(self, path):
        try:
            data = self.bpix.save_to_bytes()
            with open(path, "wb") as f:
                f.write(data)
            self.setWindowTitle(f"BPIX Studio - {path}")
            # QMessageBox.information(self, "Saved", "File saved successfully!")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open BPIX", "", "BPIX Files (*.bpix)"
        )
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            with open(path, "rb") as f:
                raw_data = f.read()
            self.bpix.load_from_bytes(raw_data)
            self.canvas.current_frame_idx = 0
            self.canvas.set_data(self.bpix)
            self.current_file = path
            self.update_ui_info()
            self.setWindowTitle(f"BPIX Studio - {path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load: {e}")


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Стилизация
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
