"""ExperimentAnalyzer V10.3: historical frame browsing and image enlargement.
Install in src/ beside the verified gui.py and gui_control.py.
No changes to collector, monitor, ROI configuration or analysis algorithms.
"""
import csv
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QPushButton,
    QMessageBox,
)
from gui_control import ControlWindow

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / 'images/raw'
RESULTS = BASE / 'results'
PROCESSED = BASE / 'images/processed'


class FinalWindow(ControlWindow):
    def __init__(self):
        self.history_ready = False
        super().__init__()
        self.setWindowTitle('ExperimentAnalyzer V10.3')
        self.history_session = None
        self.selected_frame = None  # None = follow latest
        self.history_rows = []
        self.panel_paths = {}

        bar = QHBoxLayout()
        bar.addWidget(QLabel('Frame:'))
        self.frame_picker = QComboBox()
        self.frame_picker.setMinimumWidth(220)
        bar.addWidget(self.frame_picker, 1)
        self.prev_button = self.button(bar, 'Previous', lambda: self.step_frame(-1))
        self.next_button = self.button(bar, 'Next', lambda: self.step_frame(1))
        self.latest_button = self.button(bar, 'Follow Latest', self.follow_latest)
        self.valid_button = self.button(bar, 'Last Valid', self.last_valid)
        self.open_graph_button = self.button(bar, 'Open Graph', lambda: self.open_panel(self.graph))
        self.frame_info = QLabel('')
        self.frame_info.setWordWrap(True)
        self.frame_info.setStyleSheet('color: #b9cbe0; padding: 4px;')
        root = self.centralWidget().layout()
        root.insertLayout(3, bar)
        root.insertWidget(4, self.frame_info)
        self.frame_picker.currentIndexChanged.connect(self.choose_frame)

        for panel in (self.reference, self.current, self.baseline_overlay,
                      self.previous_overlay, self.graph):
            panel.installEventFilter(self)
            panel.setCursor(Qt.CursorShape.PointingHandCursor)
            panel.setToolTip('Double-click to open the full-size image')

        # The old header said Latest Received Image; it may now show history.
        for label in self.current.parentWidget().findChildren(QLabel):
            if label is not self.current and label.text() == 'Latest Received Image':
                label.setText('Selected Received Image')
        self.history_ready = True
        self.refresh()

    def eventFilter(self, obj, event):
        if (getattr(self, 'history_ready', False)
                and obj in self.panel_paths
                and event.type() == QEvent.Type.MouseButtonDblClick
                and event.button() == Qt.MouseButton.LeftButton):
            self.open_panel(obj)
            return True
        return super().eventFilter(obj, event)

    def open_panel(self, panel):
        path = self.panel_paths.get(panel)
        if path is None or not path.is_file():
            QMessageBox.information(self, 'No image', 'There is no image for this frame.')
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self, 'Cannot open image', str(path))

    def set_panel(self, panel, path):
        self.panel_paths[panel] = path
        panel.load_image(path)

    def choose_frame(self, index):
        if index < 0:
            return
        self.selected_frame = self.frame_picker.itemData(index)
        self.refresh()

    def follow_latest(self):
        self.selected_frame = None
        self.refresh()

    def last_valid(self):
        for row in reversed(self.history_rows):
            if row.get('status') in ('OK', 'NO_VALID_PREVIOUS'):
                self.selected_frame = row['message_id']
                self.refresh()
                return
        QMessageBox.information(self, 'No valid comparison', 'No successful comparison is available in this experiment.')

    def step_frame(self, step):
        ids = [r['message_id'] for r in self.history_rows]
        if not ids:
            return
        current = ids[-1] if self.selected_frame is None else self.selected_frame
        try:
            index = ids.index(current) + step
        except ValueError:
            return
        if 0 <= index < len(ids):
            self.selected_frame = ids[index]
            self.refresh()

    def refresh(self, *args):
        # V10.1 calls refresh before our extra controls are constructed.
        if not getattr(self, 'history_ready', False):
            return super().refresh(*args)
        self.update_sessions()
        sid = self.session.currentText()
        if sid != self.history_session:
            self.history_session = sid
            self.selected_frame = None
            self.history_rows = []
        if not sid:
            return
        try:
            with (RESULTS / f'timeline_{sid}.csv').open(newline='') as f:
                rows = list(csv.DictReader(f))
        except (OSError, csv.Error):
            return
        if not rows or any(not r.get('message_id') or not r.get('filename') for r in rows):
            return
        self.history_rows = rows
        ids = [r['message_id'] for r in rows]
        # During V9 replay the CSV may temporarily contain fewer rows.
        # Keep the pinned choice, if it comes back; show latest until then.
        selected = self.selected_frame if self.selected_frame in ids else None
        index = ids.index(selected) if selected is not None else len(rows) - 1
        first, row, newest = rows[0], rows[index], rows[-1]
        state = row.get('status', '')

        entries = [('Follow latest', None)] + [
            (f"#{r['message_id']} | {r.get('timestamp', '')} | {r.get('status', '')}", r['message_id'])
            for r in rows
        ]
        self.frame_picker.blockSignals(True)
        try:
            existing = [(self.frame_picker.itemText(i), self.frame_picker.itemData(i))
                        for i in range(self.frame_picker.count())]
            if entries != existing:
                self.frame_picker.clear()
                for text, value in entries:
                    self.frame_picker.addItem(text, value)
            self.frame_picker.setCurrentIndex(index + 1 if selected is not None else 0)
        finally:
            self.frame_picker.blockSignals(False)

        self.prev_button.setEnabled(index > 0)
        self.next_button.setEnabled(index < len(rows) - 1)
        self.latest_button.setEnabled(self.selected_frame is not None)
        self.valid_button.setEnabled(any(r.get('status') in ('OK', 'NO_VALID_PREVIOUS') for r in rows))
        self.frame_info.setText(
            f"{'LIVE' if self.selected_frame is None else 'HISTORY'} | "
            f"Showing #{row['message_id']} ({index + 1}/{len(rows)}) | "
            f"Latest #{newest['message_id']}: {newest.get('status', '')} | "
            'Double-click any image to enlarge'
        )

        self.set_panel(self.reference, RAW / first['filename'])
        self.set_panel(self.current, RAW / row['filename'])
        folder = PROCESSED / f'timeline_{sid}' / Path(row['filename']).stem
        if state in ('OK', 'NO_VALID_PREVIOUS'):
            self.set_panel(self.baseline_overlay, folder / 'baseline_overlay.jpg')
            self.set_panel(self.previous_overlay, folder / 'previous_overlay.jpg' if state == 'OK' else None)
        else:
            self.set_panel(self.baseline_overlay, None)
            self.set_panel(self.previous_overlay, None)
        self.set_panel(self.graph, RESULTS / f'timeline_{sid}.png')
        self.baseline_value.setText(self.format_rate(row.get('baseline_rate')))
        self.previous_value.setText(self.format_rate(row.get('previous_rate')))
        self.frame_value.setText(str(len(rows)))
        self.status.setText(state if len(state) <= 65 else state[:62] + '...')
        self.status.setToolTip(state)
        color = '#ff6b6b' if state.startswith('FAILED') else '#4ade80' if state == 'OK' else '#facc15'
        self.status.setStyleSheet(f'color: {color}; font-weight: bold;')
        self.log.setText('\n'.join(
            f"{r.get('timestamp', '')} | ID {r['message_id']} | {r.get('status', '')}"
            for r in rows[-3:]
        ))


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = FinalWindow()
    window.show()
    sys.exit(app.exec())
