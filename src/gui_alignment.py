"""ExperimentAnalyzer V10.4: selectable alignment modes.
Install beside gui_final.py, gui_control.py and the existing analysis modules.
The same file is used as a GUI and as its analysis subprocess.
"""
import csv
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RESULTS = BASE / 'results'
CONFIG = BASE / 'config'
PROCESSED = BASE / 'images/processed'
MODES = ('Strict', 'Flexible', 'Fixed Camera')


def saved_mode(sid):
    path = RESULTS / f'timeline_{sid}.csv'
    if not path.is_file():
        return None
    with path.open(newline='') as f:
        row = next(csv.DictReader(f), {})
    mode = row.get('alignment_mode') or 'Strict'
    if mode not in MODES:
        raise ValueError(f'Unknown saved alignment mode: {mode}')
    return mode


def flexible_alignment(ref, cur, roi):
    """ORB + RANSAC similarity transform, increased translation limit only."""
    import cv2
    import numpy as np

    if ref.shape != cur.shape:
        raise ValueError('Image dimensions differ')
    h, w = ref.shape[:2]
    x, y, rw, rh = (int(roi[k]) for k in ('x', 'y', 'width', 'height'))
    if not (0 <= x < x + rw <= w and 0 <= y < y + rh <= h):
        raise ValueError('Invalid ROI bounds')
    background = np.full((h, w), 255, np.uint8)
    background[max(0, y-40):min(h, y+rh+40), max(0, x-40):min(w, x+rw+40)] = 0
    orb = cv2.ORB_create(nfeatures=4000)
    kr, dr = orb.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), background)
    kc, dc = orb.detectAndCompute(cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY), background)
    if dr is None or dc is None or len(dr) < 2:
        raise ValueError('Not enough background features')
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(dc, dr, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < .75*p[1].distance]
    if len(good) < 15:
        raise ValueError(f'Not enough good matches: {len(good)}')
    src = np.float32([kc[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kr[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    matrix, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0)
    if matrix is None or inliers is None or not np.isfinite(matrix).all():
        raise ValueError('Cannot estimate reliable transform')
    count = int(inliers.sum())
    ratio = count / len(good)
    scale = float(np.hypot(matrix[0,0], matrix[1,0]))
    angle = float(np.degrees(np.arctan2(matrix[1,0], matrix[0,0])))
    tx, ty = float(matrix[0,2]), float(matrix[1,2])
    if not (count >= 12 and ratio >= .5 and .97 <= scale <= 1.03
            and abs(angle) <= 2 and abs(tx) <= 150 and abs(ty) <= 150):
        raise ValueError(f'Unreliable alignment: inliers={count}, ratio={ratio:.3f}, '
                         f'scale={scale:.5f}, angle={angle:.3f}, tx={tx:.2f}, ty={ty:.2f}')
    aligned = cv2.warpAffine(cur, matrix, (w, h), flags=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    valid = cv2.warpAffine(np.ones((h,w), np.float32), matrix, (w,h),
                           flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0) >= 0.99999
    if not valid[y:y+rh, x:x+rw].all():
        raise ValueError('Aligned image does not fully cover ROI')
    aligned[~valid] = ref[~valid]
    return aligned, matrix


def select_alignment(mode, original, roi):
    if mode == 'Strict':
        return original
    if mode == 'Flexible':
        return lambda ref, cur: flexible_alignment(ref, cur, roi)
    if mode == 'Fixed Camera':
        def fixed(ref, cur):
            import numpy as np
            if ref.shape != cur.shape:
                raise ValueError('Image dimensions differ')
            return cur.copy(), np.float32([[1,0,0],[0,1,0]])
        return fixed
    raise ValueError(f'Unknown mode: {mode}')


def backup_if_changed(sid, mode):
    previous = saved_mode(sid)
    if previous is None or previous == mode:
        return
    target = RESULTS / 'alignment_backups' / f'{sid}_{datetime.now():%Y%m%d_%H%M%S_%f}_{previous.replace(" ", "_")}'
    target.mkdir(parents=True, exist_ok=False)
    for suffix in ('csv', 'png'):
        source = RESULTS / f'timeline_{sid}.{suffix}'
        if source.is_file():
            shutil.copy2(source, target / source.name)
    source = PROCESSED / f'timeline_{sid}'
    if source.is_dir():
        shutil.copytree(source, target / source.name)
    print(f'Previous results backed up: {target}', flush=True)


def worker(mode):
    import monitor
    import analyzer_v7 as v7
    v8 = monitor.v8
    backup_if_changed(v8.REFERENCE_ID, mode)
    v8.align_image = select_alignment(mode, v8.align_image, v7.ROI)
    original_update = monitor.update_results
    def update(rows):
        original_update([dict(row, alignment_mode=mode) for row in rows])
    monitor.update_results = update
    print(f'V10.4 alignment mode: {mode}', flush=True)
    if mode == 'Fixed Camera':
        print('WARNING: alignment disabled; camera must stay fixed.', flush=True)
    try:
        monitor.main()
    except KeyboardInterrupt:
        print('ExperimentAnalyzer stopped.', flush=True)


def gui():
    from PySide6.QtWidgets import QApplication, QComboBox, QHBoxLayout, QLabel, QMessageBox
    from gui_final import FinalWindow

    class AlignmentWindow(FinalWindow):
        def __init__(self):
            self.alignment_ready = False
            self.running_mode = None
            super().__init__()
            self.setWindowTitle('ExperimentAnalyzer V10.4')
            root = self.centralWidget().layout()
            bar = QHBoxLayout()
            bar.addWidget(QLabel('Alignment (next run):'))
            self.mode_picker = QComboBox()
            for mode in MODES:
                self.mode_picker.addItem(mode)
            bar.addWidget(self.mode_picker)
            self.mode_hint = QLabel('')
            bar.addWidget(self.mode_hint, 1)
            root.insertLayout(3, bar)
            self.mode_picker.currentTextChanged.connect(self.update_mode_hint)
            self.alignment_ready = True
            self.update_mode_hint()
            self.sync_controls()
            self.refresh()

        def update_mode_hint(self, *_):
            hints = {
                'Strict': 'Original alignment | +/-60 px',
                'Flexible': 'ORB + RANSAC | +/-150 px | ROI coverage required',
                'Fixed Camera': 'WARNING: alignment disabled; keep camera fixed',
            }
            self.mode_hint.setText(hints[self.mode_picker.currentText()])
            self.mode_hint.setStyleSheet('color: #facc15;' if self.mode_picker.currentText() == 'Fixed Camera' else 'color: #b9cbe0;')

        def external_running(self, script):
            if super().external_running(script):
                return True
            if script == 'monitor':
                return subprocess.run(['pgrep', '-f', r'(^|[ /])src/gui_alignment\.py --worker( |$)'],
                                      capture_output=True, text=True).returncode == 0
            return False

        def launch(self, process, args, reference=None):
            if process is self.monitor:
                self.running_mode = self.mode_picker.currentText()
                args = ['-u', 'src/gui_alignment.py', '--worker', self.running_mode]
            super().launch(process, args, reference=reference)

        def resume_analysis(self):
            sid = self.session.currentText()
            if not sid:
                QMessageBox.information(self, 'No experiment', 'Create a new experiment first.')
                return
            mode = self.mode_picker.currentText()
            try:
                old = saved_mode(sid)
            except (OSError, ValueError, csv.Error) as e:
                QMessageBox.warning(self, 'Cannot read results', str(e))
                return
            msg = f'Rebuild experiment #{sid} from its reference using {mode}?\nAll later raw photos will be included.'
            if old and old != mode:
                msg += f'\nPrevious {old} results will be backed up before rebuilding.'
            if mode == 'Fixed Camera':
                msg += '\nWARNING: camera movement may be detected as false change.'
            if QMessageBox.question(self, 'Resume / reanalyse', msg) != QMessageBox.StandardButton.Yes:
                return
            if sid == '211' and not (CONFIG / 'roi_211.json').exists() and (CONFIG / 'roi.json').exists():
                (CONFIG / 'roi_211.json').write_bytes((CONFIG / 'roi.json').read_bytes())
            self.start_monitor(sid)

        def new_experiment(self):
            if self.mode_picker.currentText() == 'Fixed Camera':
                if QMessageBox.question(self, 'Fixed Camera', 'Alignment will be disabled. Is the camera fixed?') != QMessageBox.StandardButton.Yes:
                    return
            super().new_experiment()

        def sync_controls(self):
            super().sync_controls()
            if not getattr(self, 'alignment_ready', False):
                return
            analyzing = self.busy(self.monitor)
            selecting = self.busy(self.roi_process)
            self.mode_picker.setEnabled(not analyzing and not selecting)
            if analyzing and self.running_mode:
                self.running_label.setText(self.running_label.text() + f' | Alignment: {self.running_mode}')

        def refresh(self, *args):
            super().refresh(*args)
            if not getattr(self, 'alignment_ready', False) or not self.history_rows:
                return
            mode = self.history_rows[0].get('alignment_mode') or 'Strict'
            label = self.frame_info.text().split(' | Results alignment:')[0]
            self.frame_info.setText(label + f' | Results alignment: {mode}')

    app = QApplication(sys.argv)
    window = AlignmentWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--worker' and sys.argv[2] in MODES:
        worker(sys.argv[2])
    elif len(sys.argv) == 1:
        gui()
    else:
        sys.exit('Usage: gui_alignment.py [--worker MODE]')
