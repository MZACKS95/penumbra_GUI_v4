
import os
import re
import sys
import subprocess
from pathlib import Path

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPushButton, QPlainTextEdit, QVBoxLayout, QWidget
)


def base_dir():
    return (
        Path(sys._MEIPASS)
        if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS')
        else Path(__file__).resolve().parent
    )


def clean_ansi(s):
    s = re.sub(r'\x1b\][^\x07]*(?:\x07|\x1b\\)', '', s)
    s = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', s)
    s = re.sub(r'\x1b[@-_]', '', s)
    return ''.join(
        c for c in s
        if c in '\n\r\t' or ord(c) >= 32
    )


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle('PenumbraGUI v2')
        self.resize(900, 680)

        self.base = base_dir()
        self.exe = self.base / 'antumbra.exe'

        # Native Windows process
        self.proc = None

        # Monitor process without blocking GUI
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(300)
        self.poll_timer.timeout.connect(self.check_process)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        heading = QLabel('PENUMBRA')
        heading.setStyleSheet(
            'font-size:24px;font-weight:700'
        )

        layout.addWidget(heading)
        layout.addWidget(
            QLabel('MediaTek utility • Antumbra CLI backend')
        )

        files = QGroupBox('Connection files')
        form = QFormLayout(files)

        self.da = self.file_row(
            form, 'DA file',
            'DA files (*.bin *.xml);;All files (*)'
        )

        self.pl = self.file_row(
            form, 'Preloader',
            'Preloader (*.bin);;All files (*)'
        )

        self.auth = self.file_row(
            form, 'Auth file',
            'Auth (*.auth *.bin);;All files (*)'
        )

        layout.addWidget(files)

        opts = QHBoxLayout()

        opts.addWidget(QLabel('Backend'))

        self.backend = QComboBox()
        self.backend.addItems([
            'auto', 'usb', 'libusb', 'serial'
        ])
        opts.addWidget(self.backend)

        opts.addWidget(QLabel('DA log'))

        self.level = QComboBox()
        self.level.addItems([
            'debug', 'info', 'trace',
            'warning', 'error', 'fatal'
        ])
        self.level.setCurrentText('debug')
        opts.addWidget(self.level)

        self.verbose = QCheckBox('Verbose')
        opts.addWidget(self.verbose)

        opts.addStretch()
        layout.addLayout(opts)

        group = QGroupBox('Operations')
        grid = QGridLayout(group)

        self.pgpt = QPushButton('Read GPT')
        self.scatter = QPushButton('Flash scatter')
        self.read = QPushButton('Read partition')
        self.write = QPushButton('Write partition')
        self.erase = QPushButton('Erase partition')

        for i, b in enumerate([
            self.pgpt, self.scatter, self.read,
            self.write, self.erase
        ]):
            grid.addWidget(b, i // 3, i % 3)

        self.pgpt.clicked.connect(
            lambda: self.run_cmd('pgpt')
        )
        self.scatter.clicked.connect(self.run_scatter)
        self.read.clicked.connect(self.run_read)
        self.write.clicked.connect(self.run_write)
        self.erase.clicked.connect(self.run_erase)

        layout.addWidget(group)

        self.partition = QLineEdit()
        self.partition.setPlaceholderText(
            'Partition name, e.g. boot'
        )

        layout.addWidget(QLabel('Partition'))
        layout.addWidget(self.partition)

        self.dest = QLineEdit()
        self.dest.setPlaceholderText('Read output file')

        drow = QHBoxLayout()
        drow.addWidget(self.dest)

        db = QPushButton('Browse…')
        db.clicked.connect(self.pick_dest)
        drow.addWidget(db)

        layout.addLayout(drow)

        self.source = QLineEdit()
        self.source.setPlaceholderText('Image/file to write')

        srow = QHBoxLayout()
        srow.addWidget(self.source)

        sb = QPushButton('Browse…')
        sb.clicked.connect(self.pick_source)
        srow.addWidget(sb)

        layout.addLayout(srow)

        bar = QHBoxLayout()
        bar.addWidget(QLabel('Console'))
        bar.addStretch()

        clear = QPushButton('Clear')
        clear.clicked.connect(
            lambda: self.console.clear()
        )
        bar.addWidget(clear)

        self.stop = QPushButton('Stop')
        self.stop.clicked.connect(self.stop_proc)
        self.stop.setEnabled(False)

        bar.addWidget(self.stop)
        layout.addLayout(bar)

        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setStyleSheet(
            'background:#111827;color:#e5e7eb;'
            'font-family:Consolas;font-size:10pt'
        )

        layout.addWidget(self.console, 1)

        self.set_busy(False)

        self.log(
            f'PenumbraGUI v2 ready. Antumbra: {self.exe}\n'
        )

    # --------------------------------------------------
    # File selection
    # --------------------------------------------------

    def file_row(self, form, label, filt):
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)

        e = QLineEdit()
        b = QPushButton('Browse…')

        b.clicked.connect(
            lambda: self.pick_file(e, filt)
        )

        row.addWidget(e)
        row.addWidget(b)

        form.addRow(label, w)
        return e

    def pick_file(self, e, f):
        p, _ = QFileDialog.getOpenFileName(
            self, 'Select file', '', f
        )

        if p:
            e.setText(p)

    def pick_dest(self):
        p, _ = QFileDialog.getSaveFileName(
            self, 'Save partition', ''
        )

        if p:
            self.dest.setText(p)

    def pick_source(self):
        self.pick_file(self.source, 'All files (*)')

    # --------------------------------------------------
    # GUI console
    # --------------------------------------------------

    def log(self, s):
        s = clean_ansi(str(s))

        if s:
            self.console.moveCursor(
                self.console.textCursor().End
            )
            self.console.insertPlainText(s)
            self.console.ensureCursorVisible()

    # --------------------------------------------------
    # Antumbra arguments
    # --------------------------------------------------

    def common_args(self):
        a = [
            '--backend', self.backend.currentText(),
            '--log-level', self.level.currentText()
        ]

        for flag, e in [
            ('--da', self.da),
            ('--pl', self.pl),
            ('--auth', self.auth)
        ]:
            value = e.text().strip()

            if value:
                a += [flag, value]

        if self.verbose.isChecked():
            a.append('--verbose')

        return a

    # --------------------------------------------------
    # Execute through real CMD console
    # --------------------------------------------------

    def run_cmd(self, cmd, extra=None):
        if self.proc is not None and self.proc.poll() is None:
            QMessageBox.warning(
                self, 'Busy',
                'A command is already running.'
            )
            return

        if not self.exe.is_file():
            QMessageBox.critical(
                self, 'Antumbra missing',
                f'Not found: {self.exe}'
            )
            return

        # Validate DA for GPT operation
        if cmd == 'pgpt':
            da_path = self.da.text().strip()

            if not da_path:
                QMessageBox.warning(
                    self, 'DA required',
                    'Pilih file Download Agent terlebih dahulu.'
                )
                return

            if not Path(da_path).is_file():
                QMessageBox.critical(
                    self, 'DA not found',
                    f'File DA tidak ditemukan:\n{da_path}'
                )
                return

        args = (
            [cmd]
            + list(extra or [])
            + self.common_args()
        )

        if cmd == 'pgpt':
            args.append('--usb-log')

        comspec = os.environ.get(
            'COMSPEC',
            r'C:\Windows\System32\cmd.exe'
        )
        
        # Build quoted Antumbra command
        antumbra_command = subprocess.list2cmdline(
            [str(self.exe)] + args
        )

        # Outer quotes are required by CMD /S /C
        command_for_cmd = '"' + antumbra_command + '"'

        

        cmd_args = [
            comspec,
            '/D',
            '/S',
            '/K',
            command_for_cmd
        ]

        self.log(
            '> Starting Antumbra in a separate CMD console...\n'
        )

        self.log(
            f'> Operation: {cmd}\n'
        )

        try:
            self.proc = subprocess.Popen(
                cmd_args,
                cwd=str(self.base),
                creationflags=subprocess.CREATE_NEW_CONSOLE
            )

        except Exception as e:
            self.proc = None

            self.log(
                f'[Launch error: {e}]\n'
            )

            QMessageBox.critical(
                self,
                'Launch error',
                str(e)
            )
            return

        self.set_busy(True)
        self.poll_timer.start()

        self.log(
            f'[CMD started: PID {self.proc.pid}]\n'
        )

        self.log(
            '[Antumbra output is displayed in the CMD window.]\n'
        )

    # --------------------------------------------------
    # Operations
    # --------------------------------------------------

    def run_scatter(self):
        p, _ = QFileDialog.getOpenFileName(
            self,
            'Select scatter file',
            '',
            'Scatter (*.txt);;All files (*)'
        )

        if p:
            self.run_cmd('scatter', [p])

    def run_read(self):
        p = self.partition.text().strip()
        d = self.dest.text().strip()

        if not p or not d:
            QMessageBox.warning(
                self, 'Input required',
                'Enter partition and output file.'
            )
            return

        self.run_cmd('read-flash', [p, d])

    def run_write(self):
        p = self.partition.text().strip()
        f = self.source.text().strip()

        if not p or not Path(f).is_file():
            QMessageBox.warning(
                self, 'Input required',
                'Enter partition and choose an existing file.'
            )
            return

        if QMessageBox.question(
            self, 'Confirm write',
            f'Write {f} to partition {p}?'
        ) == QMessageBox.Yes:
            self.run_cmd('write-flash', [p, f])

    def run_erase(self):
        p = self.partition.text().strip()

        if not p:
            QMessageBox.warning(
                self, 'Input required',
                'Enter partition name.'
            )
            return

        if QMessageBox.warning(
            self,
            'Confirm erase',
            f'Erase partition {p}? This can destroy data.',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        ) == QMessageBox.Yes:
            self.run_cmd('erase', [p])

    # --------------------------------------------------
    # Process monitoring
    # --------------------------------------------------

    def check_process(self):
        if self.proc is None:
            self.poll_timer.stop()
            self.set_busy(False)
            return

        code = self.proc.poll()

        if code is None:
            return

        self.poll_timer.stop()

        self.log(
            f'\n[CMD finished: exit code {code}]\n'
        )

        self.proc = None
        self.set_busy(False)

    # --------------------------------------------------
    # Stop process and child processes
    # --------------------------------------------------

    def stop_proc(self):
        if self.proc is None:
            return

        if self.proc.poll() is not None:
            self.check_process()
            return

        pid = self.proc.pid

        self.log(
            '[Stopping Antumbra and child processes...]\n'
        )

        try:
            subprocess.run(
                [
                    'taskkill',
                    '/PID', str(pid),
                    '/T',
                    '/F'
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False
            )

        except Exception as e:
            self.log(
                f'[Stop error: {e}]\n'
            )

        self.check_process()

    # --------------------------------------------------
    # Busy state
    # --------------------------------------------------

    def set_busy(self, b):
        for x in [
            self.pgpt, self.scatter, self.read,
            self.write, self.erase
        ]:
            x.setEnabled(not b)

        self.stop.setEnabled(b)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())
