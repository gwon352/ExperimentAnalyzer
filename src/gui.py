import sys
import csv
import math
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QLabel, QVBoxLayout, QHBoxLayout,
    QGridLayout, QComboBox, QSizePolicy
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "images/raw"
RESULTS = BASE / "results"
PROCESSED = BASE / "images/processed"


class ImagePanel(QLabel):

    def __init__(self):
        super().__init__()
        self.original = QPixmap()
        self.file_key = None

        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(160, 120)
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored,
            QSizePolicy.Policy.Ignored
        )
        self.setStyleSheet("""
            background: #10151e;
            border: 1px solid #344154;
            border-radius: 5px;
            color: #a0aec0;
        """)
        self.setText("No image")

    def load_image(self, path):

        if path is None or not path.exists():
            self.original = QPixmap()
            self.file_key = None
            self.clear()
            self.setText("No image")
            return

        try:
            stat = path.stat()
            key = (str(path), stat.st_mtime_ns, stat.st_size)

            if key == self.file_key:
                return

            pixmap = QPixmap()

            if pixmap.loadFromData(path.read_bytes()):
                self.original = pixmap
                self.file_key = key
                self.update_image()

        except OSError:
            return

    def update_image(self):

        if not self.original.isNull():
            self.setPixmap(
                self.original.scaled(
                    self.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_image()


class MonitorWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("ExperimentAnalyzer V10.1")
        self.resize(1400, 950)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        # Header
        header = QHBoxLayout()

        title = QLabel("ExperimentAnalyzer")
        title.setStyleSheet(
            "font-size: 28px; font-weight: bold;"
        )

        self.session = QComboBox()
        self.status = QLabel("Waiting for data")

        header.addWidget(title)
        header.addStretch()
        header.addWidget(QLabel("Experiment:"))
        header.addWidget(self.session)
        header.addWidget(self.status)

        layout.addLayout(header)

        # Metrics
        metrics = QHBoxLayout()

        self.baseline_value = self.metric(
            metrics, "Baseline Change"
        )
        self.previous_value = self.metric(
            metrics, "Previous Change"
        )
        self.frame_value = self.metric(
            metrics, "Total Frames"
        )

        layout.addLayout(metrics)

        # Image grid
        grid = QGridLayout()

        self.reference = self.panel(
            grid, "Reference Image", 0, 0
        )
        self.current = self.panel(
            grid, "Latest Received Image", 0, 1
        )
        self.baseline_overlay = self.panel(
            grid, "Baseline Change Detection", 1, 0
        )
        self.previous_overlay = self.panel(
            grid, "Previous Change Detection", 1, 1
        )

        layout.addLayout(grid, 5)

        # Graph
        layout.addWidget(QLabel("Change Timeline"))
        self.graph = ImagePanel()
        layout.addWidget(self.graph, 3)

        # Logs
        self.log = QLabel("Waiting...")
        self.log.setWordWrap(True)
        self.log.setStyleSheet("""
            background: #10151e;
            padding: 10px;
            font-family: monospace;
        """)

        layout.addWidget(self.log)

        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #192331;
                color: #edf2f7;
                font-size: 14px;
            }
            QComboBox {
                background: #29384c;
                padding: 6px;
                border-radius: 4px;
            }
        """)

        self.update_sessions()

        self.session.currentTextChanged.connect(
            self.refresh
        )

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)

        self.refresh()

    def metric(self, layout, title):

        box = QVBoxLayout()

        label = QLabel(title)
        value = QLabel("--")

        value.setStyleSheet("""
            font-size: 30px;
            font-weight: bold;
            color: #79b8ff;
        """)

        box.addWidget(label)
        box.addWidget(value)
        layout.addLayout(box, 1)

        return value

    def panel(self, layout, title, row, col):

        container = QWidget()
        box = QVBoxLayout(container)

        label = QLabel(title)
        label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        image = ImagePanel()

        box.addWidget(label)
        box.addWidget(image, 1)

        layout.addWidget(container, row, col)

        return image

    def update_sessions(self):

        sessions = sorted(
            [
                p.stem.split("_")[-1]
                for p in RESULTS.glob("timeline_*.csv")
                if p.stem.split("_")[-1].isdigit()
            ],
            key=int
        )

        old = self.session.currentText()

        existing = [
            self.session.itemText(i)
            for i in range(self.session.count())
        ]

        if existing != sessions:

            self.session.blockSignals(True)
            self.session.clear()
            self.session.addItems(sessions)

            if old in sessions:
                self.session.setCurrentText(old)
            elif sessions:
                self.session.setCurrentText(sessions[-1])

            self.session.blockSignals(False)

    def format_rate(self, value):

        try:
            number = float(value)

            if not math.isfinite(number):
                return "--"

            return f"{number:.2f}%"

        except (ValueError, TypeError):
            return "--"

    def refresh(self, *args):

        self.update_sessions()
        sid = self.session.currentText()

        if not sid:
            return

        path = RESULTS / f"timeline_{sid}.csv"

        try:
            with open(path, newline="") as f:
                rows = list(csv.DictReader(f))

        except OSError:
            return

        if not rows:
            return

        first = rows[0]
        latest = rows[-1]

        self.reference.load_image(
            RAW / first["filename"]
        )

        self.current.load_image(
            RAW / latest["filename"]
        )

        folder = (
            PROCESSED
            / f"timeline_{sid}"
            / Path(latest["filename"]).stem
        )

        state = latest["status"]

        if state.startswith("FAILED") or state == "BASELINE":

            self.baseline_overlay.load_image(None)
            self.previous_overlay.load_image(None)

        else:

            self.baseline_overlay.load_image(
                folder / "baseline_overlay.jpg"
            )

            self.previous_overlay.load_image(
                folder / "previous_overlay.jpg"
                if state == "OK" else None
            )

        self.graph.load_image(
            RESULTS / f"timeline_{sid}.png"
        )

        self.baseline_value.setText(
            self.format_rate(latest["baseline_rate"])
        )
        self.previous_value.setText(
            self.format_rate(latest["previous_rate"])
        )
        self.frame_value.setText(str(len(rows)))

        self.status.setText(state)

        color = (
            "#ff6b6b"
            if state.startswith("FAILED")
            else "#4ade80"
            if state == "OK"
            else "#facc15"
        )

        self.status.setStyleSheet(
            f"color: {color}; font-weight: bold;"
        )

        logs = []

        for row in rows[-3:]:
            logs.append(
                f"{row['timestamp']} | "
                f"ID {row['message_id']} | "
                f"{row['status']}"
            )

        self.log.setText("\n".join(logs))


if __name__ == "__main__":

    app = QApplication(sys.argv)
    window = MonitorWindow()
    window.show()

    sys.exit(app.exec())
