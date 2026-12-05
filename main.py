
import os
import re
import sys
from pathlib import Path

from PyQt5.QtCore import QProcess
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)


def base_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)

    return Path(__file__).resolve().parent


def clean_ansi(text):
    """Remove ANSI terminal escape sequences."""
    text = re.sub(r"\x1B\[[0-?]*[ -/]*[@-~]", "", text)
    text = re.sub(r"\x1B\][^\x07]*(?:\x07|\x1B\\)", "", text)
    text = re.sub(r"\x1B[@-_]", "", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    return text


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("PenumbraGUI v2")
        self.resize(950, 720)

        self.base = base_dir()
        self.exe = self.base / "antumbra.exe"

        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(str(self.base))

        self.proc.readyReadStandardOutput.connect(self.read_out)
        self.proc.readyReadStandardError.connect(self.read_err)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.proc_error)

        self.build_ui()

    # ---------------------------------------------------------
    # UI
    # ---------------------------------------------------------

    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)

        title = QLabel("PenumbraGUI v2")
        title.setStyleSheet(
            "font-size: 22px; font-weight: bold; padding: 5px;"
        )
        main_layout.addWidget(title)

        subtitle = QLabel("MediaTek Flash Tool - Antumbra Engine")
        subtitle.setStyleSheet("color: gray;")
        main_layout.addWidget(subtitle)

        # -----------------------------------------------------
        # File configuration
        # -----------------------------------------------------

        files_group = QGroupBox("File Configuration")
        files_layout = QFormLayout(files_group)

        self.da = self.file_row(
            files_layout,
            "Download Agent (DA)",
            "DA files (*.bin *.xml);;All files (*)"
        )

        self.pl = self.file_row(
            files_layout,
            "Preloader",
            "Preloader (*.bin);;All files (*)"
        )

        self.auth = self.file_row(
            files_layout,
            "Authentication",
            "Auth files (*.auth *.bin);;All files (*)"
        )

        main_layout.addWidget(files_group)

        # -----------------------------------------------------
        # Device options
        # -----------------------------------------------------

        options_group = QGroupBox("Device Options")
        options_layout = QGridLayout(options_group)

        options_layout.addWidget(QLabel("Backend"), 0, 0)

        self.backend = QComboBox()
        self.backend.addItems([
            "auto",
            "usb",
            "libusb",
            "serial"
        ])
        options_layout.addWidget(self.backend, 0, 1)

        options_layout.addWidget(QLabel("DA Log Level"), 0, 2)

        self.level = QComboBox()
        self.level.addItems([
            "debug",
            "info",
            "trace",
            "warning",
            "error",
            "fatal"
        ])
        self.level.setCurrentText("debug")
        options_layout.addWidget(self.level, 0, 3)

        self.verbose = QCheckBox("Verbose output")
        options_layout.addWidget(self.verbose, 1, 0, 1, 2)

        main_layout.addWidget(options_group)

        # -----------------------------------------------------
        # Flash operations
        # -----------------------------------------------------

        operations_group = QGroupBox("Operations")
        operations_layout = QGridLayout(operations_group)

        self.pgpt = QPushButton("Read GPT")
        self.pgpt.clicked.connect(
            lambda: self.run_cmd("pgpt")
        )
        operations_layout.addWidget(self.pgpt, 0, 0)

        self.scatter_file = self.file_row(
            None,
            "",
            "Scatter files (*.txt *.xml);;All files (*)"
        )

        self.scatter = QPushButton("Flash Scatter")
        self.scatter.clicked.connect(self.flash_scatter)

        operations_layout.addWidget(self.scatter_file, 1, 0)
        operations_layout.addWidget(self.scatter, 1, 1)

        # Read partition
        self.read_partition = QLineEdit()
        self.read_partition.setPlaceholderText("Partition name")

        self.read_output = QLineEdit()
        self.read_output.setPlaceholderText("Output file")

        read_output_button = QPushButton("Browse")
        read_output_button.clicked.connect(self.select_read_output)

        read_row = QHBoxLayout()
        read_row.addWidget(self.read_output)
        read_row.addWidget(read_output_button)

        read_widget = QWidget()
        read_widget.setLayout(read_row)

        self.read_button = QPushButton("Read Partition")
        self.read_button.clicked.connect(self.read_partition_cmd)

        operations_layout.addWidget(self.read_partition, 2, 0)
        operations_layout.addWidget(read_widget, 2, 1)
        operations_layout.addWidget(self.read_button, 2, 2)

        # Write partition
        self.write_partition = QLineEdit()
        self.write_partition.setPlaceholderText("Partition name")

        self.write_file = self.file_row(
            None,
            "",
            "Image files (*.bin *.img);;All files (*)"
        )

        self.write_button = QPushButton("Write Partition")
        self.write_button.clicked.connect(self.write_partition_cmd)

        operations_layout.addWidget(self.write_partition, 3, 0)
        operations_layout.addWidget(self.write_file, 3, 1)
        operations_layout.addWidget(self.write_button, 3, 2)

        # Erase partition
        self.erase_partition = QLineEdit()
        self.erase_partition.setPlaceholderText("Partition name")

        self.erase_button = QPushButton("Erase Partition")
        self.erase_button.clicked.connect(self.erase_partition_cmd)

        operations_layout.addWidget(self.erase_partition, 4, 0)
        operations_layout.addWidget(self.erase_button, 4, 1)

        main_layout.addWidget(operations_group)

        # -----------------------------------------------------
        # Console
        # -----------------------------------------------------

        console_group = QGroupBox("Antumbra Output")
        console_layout = QVBoxLayout(console_group)

        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setStyleSheet(
            "font-family: Consolas, monospace;"
            "font-size: 10pt;"
        )

        console_layout.addWidget(self.output)

        console_buttons = QHBoxLayout()

        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.output.clear)

        self.stop_button = QPushButton("Stop Process")
        self.stop_button.clicked.connect(self.stop_process)
        self.stop_button.setEnabled(False)

        console_buttons.addWidget(self.clear_button)
        console_buttons.addStretch()
        console_buttons.addWidget(self.stop_button)

        console_layout.addLayout(console_buttons)

        main_layout.addWidget(console_group, 1)

        # -----------------------------------------------------
        # Status
        # -----------------------------------------------------

        self.status = QLabel("Ready")
        self.status.setStyleSheet(
            "padding: 5px; color: gray;"
        )
        main_layout.addWidget(self.status)

    # ---------------------------------------------------------
    # File selector helper
    # ---------------------------------------------------------

    def file_row(self, form, label, file_filter):
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)

        edit = QLineEdit()
        edit.setPlaceholderText("Select file...")
        button = QPushButton("Browse")

        button.clicked.connect(
            lambda: self.select_file(edit, file_filter)
        )

        layout.addWidget(edit)
        layout.addWidget(button)

        if form is not None:
            form.addRow(label, container)

        return edit

    def select_file(self, edit, file_filter):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Select File",
            str(self.base),
            file_filter
        )

        if filename:
            edit.setText(filename)

    def select_read_output(self):
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Save Partition",
            str(self.base),
            "Binary files (*.bin);;All files (*)"
        )

        if filename:
            self.read_output.setText(filename)

    # ---------------------------------------------------------
    # Command arguments
    # ---------------------------------------------------------

    def common_args(self):
        args = [
            "--backend",
            self.backend.currentText(),
            "--log-level",
            self.level.currentText()
        ]

        for flag, edit in [
            ("--da", self.da),
            ("--pl", self.pl),
            ("--auth", self.auth)
        ]:
            value = edit.text().strip()

            if value:
                args.extend([flag, value])

        if self.verbose.isChecked():
            args.append("--verbose")

        return args

    # ---------------------------------------------------------
    # Run Antumbra
    # ---------------------------------------------------------

    def run_cmd(self, cmd, extra=None):
        if self.proc.state() != QProcess.NotRunning:
            QMessageBox.warning(
                self,
                "Busy",
                "A command is already running."
            )
            return

        if not self.exe.is_file():
            QMessageBox.critical(
                self,
                "Antumbra Missing",
                f"Not found:\n{self.exe}"
            )
            return

        # Read GPT requires a valid DA file.
        if cmd == "pgpt":
            da_path = self.da.text().strip()

            if not da_path:
                QMessageBox.warning(
                    self,
                    "DA Required",
                    "Pilih file Download Agent terlebih dahulu."
                )
                return

            if not Path(da_path).is_file():
                QMessageBox.critical(
                    self,
                    "DA Not Found",
                    f"File DA tidak ditemukan:\n{da_path}"
                )
                return

        args = [cmd] + list(extra or []) + self.common_args()

        # Enable USB diagnostics for GPT reading.
        if cmd == "pgpt":
            args.append("--usb-log")

        command_text = "antumbra.exe " + " ".join(
            '"' + arg + '"' if " " in arg else arg
            for arg in args
        )

        self.log("> " + command_text + "\n")

        self.proc.setProgram(str(self.exe))
        self.proc.setArguments(args)
        self.proc.start()

        self.set_busy(True)

    # ---------------------------------------------------------
    # Operation handlers
    # ---------------------------------------------------------

    def flash_scatter(self):
        scatter_path = self.scatter_file.text().strip()

        if not scatter_path:
            QMessageBox.warning(
                self,
                "Scatter Required",
                "Pilih file scatter terlebih dahulu."
            )
            return

        if not Path(scatter_path).is_file():
            QMessageBox.critical(
                self,
                "Scatter Not Found",
                f"File tidak ditemukan:\n{scatter_path}"
            )
            return

        self.run_cmd("scatter", [scatter_path])

    def read_partition_cmd(self):
        partition = self.read_partition.text().strip()
        output = self.read_output.text().strip()

        if not partition or not output:
            QMessageBox.warning(
                self,
                "Missing Information",
                "Isi nama partition dan output file."
            )
            return

        self.run_cmd(
            "read-flash",
            [partition, output]
        )

    def write_partition_cmd(self):
        partition = self.write_partition.text().strip()
        filename = self.write_file.text().strip()

        if not partition or not filename:
            QMessageBox.warning(
                self,
                "Missing Information",
                "Isi nama partition dan pilih file image."
            )
            return

        if not Path(filename).is_file():
            QMessageBox.critical(
                self,
                "File Not Found",
                f"File tidak ditemukan:\n{filename}"
            )
            return

        answer = QMessageBox.question(
            self,
            "Confirm Write",
            f"Write file to partition '{partition}'?\n\n"
            "This operation can overwrite existing data.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        self.run_cmd(
            "write-flash",
            [partition, filename]
        )

    def erase_partition_cmd(self):
        partition = self.erase_partition.text().strip()

        if not partition:
            QMessageBox.warning(
                self,
                "Missing Partition",
                "Masukkan nama partition."
            )
            return

        answer = QMessageBox.question(
            self,
            "Confirm Erase",
            f"Erase partition '{partition}'?\n\n"
            "This operation cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if answer != QMessageBox.Yes:
            return

        self.run_cmd(
            "erase",
            [partition]
        )

    # ---------------------------------------------------------
    # Process output
    # ---------------------------------------------------------

    def log(self, text):
        text = clean_ansi(text)

        if text:
            self.output.moveCursor(
                self.output.textCursor().End
            )
            self.output.insertPlainText(text)
            self.output.ensureCursorVisible()

    def read_out(self):
        data = bytes(
            self.proc.readAllStandardOutput()
        )

        if data:
            self.log(
                data.decode("utf-8", errors="replace")
            )

    def read_err(self):
        data = bytes(
            self.proc.readAllStandardError()
        )

        if data:
            self.log(
                data.decode("utf-8", errors="replace")
            )

    # ---------------------------------------------------------
    # Process state
    # ---------------------------------------------------------

    def set_busy(self, busy):
        self.pgpt.setEnabled(not busy)
        self.scatter.setEnabled(not busy)
        self.read_button.setEnabled(not busy)
        self.write_button.setEnabled(not busy)
        self.erase_button.setEnabled(not busy)

        self.stop_button.setEnabled(busy)

        self.status.setText(
            "Antumbra is running..." if busy else "Ready"
        )

    def finished(self, exit_code, exit_status):
        self.read_out()
        self.read_err()

        self.log(
            f"\n[Process finished: exit code {exit_code}]\n"
        )

        if exit_code == 0:
            self.status.setText("Completed successfully")
        else:
            self.status.setText(
                f"Process failed (exit code {exit_code})"
            )

        self.set_busy(False)

    def proc_error(self, error):
        self.log(
            f"\n[QProcess error: {self.proc.errorString()}]\n"
        )

        if self.proc.state() == QProcess.NotRunning:
            self.set_busy(False)

    def stop_process(self):
        if self.proc.state() != QProcess.NotRunning:
            self.proc.kill()
            self.log("\n[Process terminated by user]\n")

    # ---------------------------------------------------------
    # Close event
    # ---------------------------------------------------------

    def closeEvent(self, event):
        if self.proc.state() != QProcess.NotRunning:
            answer = QMessageBox.question(
                self,
                "Process Running",
                "Antumbra is still running. Close anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if answer != QMessageBox.Yes:
                event.ignore()
                return

            self.proc.kill()

        event.accept()


# -------------------------------------------------------------
# Application entry point
# -------------------------------------------------------------

def main():
    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
