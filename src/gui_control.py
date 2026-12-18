"""ExperimentAnalyzer V10.2: process controls for the existing V10.1 GUI."""
import os
import re
import sys
import subprocess
import json
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, QTimer
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QGridLayout, QPushButton, QLabel,
    QInputDialog, QMessageBox, QPlainTextEdit
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from gui import MonitorWindow

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / 'images/raw'
RESULTS = BASE / 'results'
CONFIG = BASE / 'config'


class ControlWindow(MonitorWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('ExperimentAnalyzer V10.2')
        self.resize(1400, 950)
        self.active_id = None
        self.pending_id = None
        self.roi_id = None
        self.closing = False
        self.collector = QProcess(self)
        self.monitor = QProcess(self)
        self.roi_process = QProcess(self)
        self.process_log = QPlainTextEdit()
        self.process_log.setReadOnly(True)
        self.process_log.setMaximumBlockCount(250)
        self.process_log.setMaximumHeight(100)
        self.process_log.setPlaceholderText('Process log')
        root = self.centralWidget().layout()
        bar = QHBoxLayout()
        self.collect_start = self.button(bar, 'Start Collector', self.start_collector)
        self.collect_stop = self.button(bar, 'Stop Collector', lambda: self.stop_process(self.collector))
        self.new_button = self.button(bar, 'New Experiment', self.new_experiment)
        self.resume_button = self.button(bar, 'Start / Resume Analysis', self.resume_analysis)
        self.stop_button = self.button(bar, 'Stop Analysis', lambda: self.stop_process(self.monitor))
        self.button(bar, 'Open Results', lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(RESULTS))))
        bar.addStretch()
        root.insertLayout(1, bar)
        self.running_label = QLabel('Collector: STOPPED | Analysis: STOPPED')
        root.insertWidget(2, self.running_label)
        root.addWidget(self.process_log)

        # Four images side by side, preserving each image's aspect ratio.
        for i in range(root.count()):
            grid = root.itemAt(i).layout()
            if isinstance(grid, QGridLayout):
                panels = [self.reference, self.current, self.baseline_overlay, self.previous_overlay]
                for panel in panels:
                    grid.removeWidget(panel.parentWidget())
                for col, panel in enumerate(panels):
                    grid.addWidget(panel.parentWidget(), 0, col)
                    grid.setColumnStretch(col, 1)
                grid.setRowStretch(0, 1)
                grid.setRowStretch(1, 0)
                break

        for process, name in [(self.collector, 'collector'), (self.monitor, 'analysis'), (self.roi_process, 'ROI')]:
            process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            process.readyReadStandardOutput.connect(lambda p=process, n=name: self.read_output(p, n))
            process.errorOccurred.connect(lambda error, n=name: self.log_line(f'{n}: {error}'))
            process.finished.connect(lambda code, status, n=name: self.log_line(f'{n} exited: {code}'))
        self.roi_process.finished.connect(self.roi_finished)
        self.monitor.finished.connect(self.monitor_finished)
        self.control_timer = QTimer(self)
        self.control_timer.timeout.connect(self.sync_controls)
        self.control_timer.start(500)
        self.sync_controls()

    def button(self, layout, title, callback):
        b = QPushButton(title)
        b.setStyleSheet('QPushButton {background:#29384c; padding:8px; border-radius:4px;} QPushButton:disabled {color:#718096;}')
        b.clicked.connect(callback)
        layout.addWidget(b)
        return b

    @staticmethod
    def busy(process):
        return process.state() != QProcess.ProcessState.NotRunning

    def log_line(self, text):
        self.process_log.appendPlainText(str(text))

    def read_output(self, process, name):
        data = bytes(process.readAllStandardOutput()).decode('utf-8', errors='replace').rstrip()
        if data:
            self.log_line(f'[{name}] {data}')

    def external_running(self, script):
        # Linux: refuse duplicate workers (including ones started in another terminal).
        pattern = rf'(^|[ /])src/{re.escape(script)}\.py( |$)'
        result = subprocess.run(['pgrep', '-f', pattern], capture_output=True, text=True)
        return result.returncode == 0

    def launch(self, process, args, reference=None):
        env = QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONUNBUFFERED', '1')
        env.remove('EXPERIMENT_REFERENCE_ID')
        if reference is not None:
            env.insert('EXPERIMENT_REFERENCE_ID', str(reference))
        process.setProcessEnvironment(env)
        process.setWorkingDirectory(str(BASE))
        process.setProgram(sys.executable)
        process.setArguments(args)
        process.start()

    def start_collector(self):
        if self.busy(self.collector):
            return
        if self.external_running('collector'):
            QMessageBox.warning(self, 'Collector already running', 'Stop the old collector terminal with Ctrl+C first.')
            return
        self.launch(self.collector, ['-u', 'src/collector.py'])
        self.sync_controls()

    def start_monitor(self, sid):
        if self.closing or self.busy(self.monitor):
            return
        if self.external_running('monitor'):
            QMessageBox.warning(self, 'Analysis already running', 'Stop the old monitor terminal with Ctrl+C first.')
            return
        if not (CONFIG / f'roi_{sid}.json').exists():
            QMessageBox.warning(self, 'ROI missing', 'Set the ROI for this experiment first.')
            return
        self.active_id = str(sid)
        self.pending_id = str(sid)
        self.launch(self.monitor, ['-u', 'src/monitor.py'], reference=sid)
        self.sync_controls()

    def new_experiment(self):
        if self.busy(self.monitor) or self.busy(self.roi_process):
            return
        if self.external_running('monitor'):
            QMessageBox.warning(self, 'Analysis running', 'Stop the old monitor terminal first.')
            return
        files = sorted((p.name for p in RAW.glob('*.jpg') if re.fullmatch(r'\d{8}_\d{6}_\d+\.jpg', p.name)), reverse=True)
        if not files:
            QMessageBox.information(self, 'No photos', 'Start Collector and send a photo first.')
            return
        filename, ok = QInputDialog.getItem(self, 'New Experiment', 'Select reference image (newest first):', files, 0, False)
        if not ok:
            return
        sid = Path(filename).stem.split('_')[-1]
        if (RESULTS / f'timeline_{sid}.csv').exists():
            QMessageBox.information(self, 'Existing experiment', 'Select this experiment in the menu and use Start / Resume Analysis. Choose a new reference for a new experiment.')
            return
        self.roi_id = sid
        code = (
            'import sys; sys.path.insert(0, "src"); '
            'import analyzer_v6 as v6; '
            f'v6.CONFIG = v6.BASE / "config/roi_{sid}.json"; '
            f'v6.select_roi(v6.load_image({int(sid)}))'
        )
        self.launch(self.roi_process, ['-u', '-c', code])
        self.sync_controls()

    def roi_finished(self, code, status):
        sid, self.roi_id = self.roi_id, None
        if self.closing:
            return
        if code == 0 and sid and (CONFIG / f'roi_{sid}.json').exists():
            self.start_monitor(sid)
        else:
            self.log_line('ROI not saved. Experiment not started.')
        self.sync_controls()

    def resume_analysis(self):
        sid = self.session.currentText()
        if not sid:
            QMessageBox.information(self, 'No experiment', 'Create a new experiment first.')
            return
        # V9 replays every frame from the reference; old sessions can include later captures.
        answer = QMessageBox.question(self, 'Resume analysis', 'V9 will rebuild this session from the reference, including later raw photos. Continue?')
        if answer != QMessageBox.StandardButton.Yes:
            return
        if sid == '211' and not (CONFIG / 'roi_211.json').exists() and (CONFIG / 'roi.json').exists():
            # Preserve the original configuration and create the session-specific copy.
            (CONFIG / 'roi_211.json').write_bytes((CONFIG / 'roi.json').read_bytes())
        self.start_monitor(sid)

    def monitor_finished(self, *_):
        self.active_id = None
        self.pending_id = None
        self.sync_controls()

    def stop_process(self, process):
        if self.busy(process):
            pid = process.processId()
            process.terminate()
            QTimer.singleShot(4000, lambda: process.kill() if self.busy(process) and process.processId() == pid else None)
        self.sync_controls()

    def sync_controls(self):
        collecting = self.busy(self.collector)
        analyzing = self.busy(self.monitor)
        selecting = self.busy(self.roi_process)
        self.collect_start.setEnabled(not collecting)
        self.collect_stop.setEnabled(collecting)
        self.new_button.setEnabled(not analyzing and not selecting)
        self.resume_button.setEnabled(not analyzing and not selecting and bool(self.session.currentText()))
        self.stop_button.setEnabled(analyzing)
        self.running_label.setText(
            f'Collector: {"RUNNING" if collecting else "STOPPED"} | '
            f'Analysis: {"RUNNING #" + str(self.active_id) if analyzing else "STOPPED"}'
            + (' | Selecting ROI' if selecting else '')
        )
        if self.pending_id and (RESULTS / f'timeline_{self.pending_id}.csv').exists():
            self.update_sessions()
            self.session.setCurrentText(self.pending_id)
            if self.session.currentText() == self.pending_id:
                self.pending_id = None

    def closeEvent(self, event):
        self.closing = True
        self.control_timer.stop()
        self.timer.stop()
        for p in (self.roi_process, self.monitor, self.collector):
            if self.busy(p):
                p.terminate()
                if not p.waitForFinished(3000):
                    p.kill()
                    p.waitForFinished(1000)
        event.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = ControlWindow()
    window.show()
    sys.exit(app.exec())
