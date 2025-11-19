from __future__ import annotations

import sys
import threading
from pathlib import Path
from datetime import datetime

from PyQt6.QtCore import QTimer, Qt, QPropertyAnimation, QEasingCurve, QRect, QSize, pyqtSignal, QObject
from PyQt6.QtGui import QPixmap, QPainter, QColor, QLinearGradient, QPen, QFont, QIcon, QPalette, QImage
from PyQt6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QPushButton,
    QFileDialog,
    QProgressBar,
    QListWidget,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QStackedWidget,
    QMessageBox,
    QGraphicsOpacityEffect,
    QFrame,
    QScrollArea,
    QSizePolicy,
    QListWidgetItem,
)

from pc_app.config import APP_NAME
from pc_app.db import init_db, TransferHistory
from pc_app.discovery import DiscoveryBroadcaster, DiscoveryListener, DiscoveredDevice
from pc_app.qr_utils import generate_pairing_qr_payload, generate_qr_image
from pc_app.transfer_server import TransferServer, TransferProgress, TransferClient


class CircularProgress(QWidget):
    """Animated circular progress indicator."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = 0
        self.setFixedSize(120, 120)

    def setValue(self, val: int) -> None:
        self.value = max(0, min(100, val))
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Background circle
        painter.setPen(QPen(QColor("#1e293b"), 8))
        painter.drawEllipse(10, 10, 100, 100)

        # Progress arc
        gradient = QLinearGradient(0, 0, 120, 120)
        gradient.setColorAt(0, QColor("#06b6d4"))
        gradient.setColorAt(1, QColor("#3b82f6"))
        painter.setPen(QPen(gradient, 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        span_angle = int(self.value * 3.6 * 16)
        painter.drawArc(10, 10, 100, 100, 90 * 16, -span_angle)

        # Center text
        painter.setPen(QColor("#e5e7eb"))
        painter.setFont(QFont("Segoe UI", 18, QFont.Weight.Bold))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, f"{self.value}%")


class HistoryCard(QFrame):
    """Card widget displaying a single transfer history item with thumbnail."""
    def __init__(self, history: TransferHistory, parent=None):
        super().__init__(parent)
        self.setObjectName("HistoryCard")
        self.setFixedHeight(80)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        # Thumbnail (placeholder or actual image for images/videos)
        thumb_label = QLabel()
        thumb_label.setFixedSize(60, 60)
        thumb_label.setStyleSheet("background-color: #1e293b; border-radius: 8px;")
        # Try to load thumbnail if it's an image
        try:
            file_path = Path.home() / "FastShareDownloads" / history.file_name
            if file_path.suffix.lower() in [".png", ".jpg", ".jpeg", ".gif", ".bmp"]:
                pixmap = QPixmap(str(file_path))
                if not pixmap.isNull():
                    thumb_label.setPixmap(pixmap.scaled(60, 60, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
            else:
                # Show file icon placeholder
                thumb_label.setText("📄")
                thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                thumb_label.setStyleSheet("background-color: #1e293b; border-radius: 8px; font-size: 28px;")
        except Exception:
            thumb_label.setText("📄")
            thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb_label.setStyleSheet("background-color: #1e293b; border-radius: 8px; font-size: 28px;")

        layout.addWidget(thumb_label)

        # Info
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)
        name_label = QLabel(history.file_name)
        name_label.setStyleSheet("color: #f9fafb; font-weight: 600;")
        name_label.setWordWrap(False)

        detail_text = f"{history.direction.capitalize()} • {history.device_name} • {history.speed_mbps or '0'} Mbps"
        detail_label = QLabel(detail_text)
        detail_label.setStyleSheet("color: #94a3b8; font-size: 11px;")

        info_layout.addWidget(name_label)
        info_layout.addWidget(detail_label)
        layout.addLayout(info_layout)
        layout.addStretch()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1024, 640)
        self.setMinimumSize(900, 600)

        init_db()

        # Core widgets reused across modes
        self.devices_list = QListWidget()
        self.devices_list.setObjectName("DevicesList")
        self.qr_label = QLabel("QR code will appear here")
        self.qr_label.setFixedSize(260, 260)
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.progress_bar = QProgressBar()
        self.speed_label = QLabel("Speed: 0 MB/s")
        self.current_file_label = QLabel("No active transfer")

        self.circular_progress = CircularProgress()

        self.show_qr_btn = QPushButton("Generate QR")
        self.show_qr_btn.clicked.connect(self.on_show_qr)

        self.send_file_btn = QPushButton("Select files to send")
        self.send_file_btn.clicked.connect(self.on_send_file)

        # Top title
        title = QLabel("FastShare for Windows")
        title.setObjectName("TitleLabel")

        subtitle = QLabel("Ultra-fast offline sharing between your PC and Android")
        subtitle.setObjectName("SubtitleLabel")

        # Mode buttons: Send / Receive
        self.btn_mode_send = QPushButton("Send")
        self.btn_mode_receive = QPushButton("Receive")
        self.btn_mode_send.setObjectName("SendButton")
        self.btn_mode_receive.setObjectName("ReceiveButton")
        self.btn_mode_send.clicked.connect(lambda: self.switch_mode("send"))
        self.btn_mode_receive.clicked.connect(lambda: self.switch_mode("receive"))

        # --- Left content card (Send/Receive) ---
        left_card = QFrame()
        left_card.setObjectName("GlassCard")
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(18, 18, 18, 18)
        left_layout.setSpacing(16)

        # Send page (device list + progress + select files)
        send_page = QWidget()
        send_layout = QVBoxLayout(send_page)
        send_layout.setSpacing(10)
        send_layout.addWidget(QLabel("Nearby devices"))
        send_layout.addWidget(self.devices_list)

        # Active transfer label (file name + percentage)
        self.current_file_label.setStyleSheet("color: #e5e7eb; font-size: 12px;")
        send_layout.addWidget(self.current_file_label)

        progress_row = QHBoxLayout()
        progress_row.addWidget(self.circular_progress)
        text_col = QVBoxLayout()
        text_col.addWidget(self.speed_label)
        text_col.addWidget(self.progress_bar)
        progress_row.addLayout(text_col)
        send_layout.addLayout(progress_row)
        send_layout.addWidget(self.send_file_btn, alignment=Qt.AlignmentFlag.AlignRight)

        # Receive page (QR code + button)
        receive_page = QWidget()
        recv_layout = QVBoxLayout(receive_page)
        recv_layout.setSpacing(12)
        recv_layout.addStretch(1)
        qr_row = QHBoxLayout()
        qr_row.addStretch(1)
        qr_row.addWidget(self.qr_label)
        qr_row.addStretch(1)
        recv_layout.addLayout(qr_row)
        recv_layout.addWidget(self.show_qr_btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        recv_layout.addStretch(2)

        # Stacked widget containing the two modes
        self.stack = QStackedWidget()
        self.stack.addWidget(send_page)     # index 0
        self.stack.addWidget(receive_page)  # index 1

        # Simple fade-in animation when switching modes
        self.opacity_effect = QGraphicsOpacityEffect(self.stack)
        self.stack.setGraphicsEffect(self.opacity_effect)
        self.fade_anim = QPropertyAnimation(self.opacity_effect, b"opacity", self)
        self.fade_anim.setDuration(350)
        self.fade_anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.fade_anim.setStartValue(0.0)
        self.fade_anim.setEndValue(1.0)

        mode_layout = QHBoxLayout()
        mode_layout.addStretch(1)
        mode_layout.addWidget(self.btn_mode_send)
        mode_layout.addWidget(self.btn_mode_receive)
        mode_layout.addStretch(1)

        left_layout.addLayout(mode_layout)
        left_layout.addWidget(self.stack)

        # --- Right history card ---
        right_card = QFrame()
        right_card.setObjectName("GlassCard")
        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(18, 18, 18, 18)
        right_layout.setSpacing(10)

        history_title = QLabel("Recent transfers")
        history_title.setObjectName("HistoryTitle")
        right_layout.addWidget(history_title)

        self.history_container = QWidget()
        self.history_layout = QVBoxLayout(self.history_container)
        self.history_layout.setContentsMargins(0, 0, 0, 0)
        self.history_layout.setSpacing(8)
        self.history_layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.history_container)
        right_layout.addWidget(scroll)

        # --- Main page layout ---
        header_layout = QVBoxLayout()
        header_layout.addWidget(title)
        header_layout.addWidget(subtitle)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(16)
        cards_row.addWidget(left_card, stretch=2)
        cards_row.addWidget(right_card, stretch=1)

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(18)
        main_layout.addLayout(header_layout)
        main_layout.addLayout(cards_row)

        container = QWidget()
        container.setLayout(main_layout)
        self.setCentralWidget(container)

        # Apply styling and default mode
        self.apply_styles()
        self.switch_mode("receive")

        # Discovery and transfer backend
        self._discovered: dict[str, DiscoveredDevice] = {}
        self._discovery_stop = threading.Event()

        self.transfer_server = TransferServer(
            download_dir=Path.home() / "FastShareDownloads",
            on_progress=self.on_transfer_progress,
        )
        self.transfer_server.download_dir.mkdir(parents=True, exist_ok=True)

        self.transfer_server.start()

        from pc_app.config import TRANSFER_PORT

        self.discovery_broadcaster = DiscoveryBroadcaster(
            device_id="pc-1", transfer_port=TRANSFER_PORT, stop_event=self._discovery_stop
        )
        self.discovery_listener = DiscoveryListener(
            on_device=self.on_device_discovered, stop_event=self._discovery_stop
        )
        self.discovery_broadcaster.start()
        self.discovery_listener.start()

        self._ui_refresh = QTimer()
        self._ui_refresh.timeout.connect(self.refresh_devices_ui)
        self._ui_refresh.start(1000)

        # Load history on startup
        self.refresh_history()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._discovery_stop.set()
        self.transfer_server.stop()
        super().closeEvent(event)

    def on_device_discovered(self, dev: DiscoveredDevice) -> None:
        self._discovered[dev.device_id] = dev

    def refresh_devices_ui(self) -> None:
        self.devices_list.clear()
        for dev in self._discovered.values():
            self.devices_list.addItem(f"{dev.name} ({dev.os}) @ {dev.ip}:{dev.port} [{dev.connection_type}]")

    def on_show_qr(self) -> None:
        payload = generate_pairing_qr_payload()
        buf = generate_qr_image(payload)
        pixmap = QPixmap()
        pixmap.loadFromData(buf.getvalue(), "PNG")
        self.qr_label.setPixmap(pixmap.scaled(self.qr_label.size()))

    def on_send_file(self) -> None:
        current_row = self.devices_list.currentRow()
        if current_row < 0 or not self._discovered:
            QMessageBox.warning(self, "No device selected", "Please select a device from the list first.")
            return
        dev = list(self._discovered.values())[current_row]
        files, _ = QFileDialog.getOpenFileNames(self, "Select files to send")
        if not files:
            return
        for file_path in files:
            client = TransferClient(server_ip=dev.ip)
            threading.Thread(target=client.send_file, args=(Path(file_path),), daemon=True).start()

    def on_transfer_progress(self, prog: TransferProgress) -> None:
        pct = int((prog.bytes_transferred / max(prog.file_size, 1)) * 100)
        self.progress_bar.setValue(pct)
        self.circular_progress.setValue(pct)
        self.speed_label.setText(f"Speed: {prog.speed_mbps:.2f} MB/s")
        self.current_file_label.setText(f"Receiving {prog.file_name} - {pct}%")
        if prog.bytes_transferred >= prog.file_size:
            self.current_file_label.setText(f"Completed {prog.file_name}")
            # Refresh history when a transfer completes
            self.refresh_history()

    def refresh_history(self) -> None:
        # Clear existing cards (except trailing stretch)
        while self.history_layout.count() > 0:
            item = self.history_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        # Re-add latest transfers
        for hist in (
            TransferHistory.select()
            .order_by(TransferHistory.started_at.desc())
            .limit(15)
        ):
            card = HistoryCard(hist)
            self.history_layout.addWidget(card)
        self.history_layout.addStretch(1)

    def switch_mode(self, mode: str) -> None:
        """Switch between Send and Receive modes with a fade animation."""
        index = 0 if mode == "send" else 1
        self.stack.setCurrentIndex(index)
        self.opacity_effect.setOpacity(0.0)
        self.fade_anim.stop()
        self.fade_anim.start()

    def apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #020617,
                    stop:0.5 #0f172a,
                    stop:1 #020617
                );
            }
            #TitleLabel {
                color: #e5e7eb;
                font-size: 26px;
                font-weight: 700;
                padding-bottom: 4px;
            }
            #SubtitleLabel {
                color: #9ca3af;
                font-size: 12px;
                letter-spacing: 1px;
            }
            #HistoryTitle {
                color: #e5e7eb;
                font-size: 14px;
                font-weight: 600;
            }
            QFrame#GlassCard {
                background-color: rgba(15, 23, 42, 200);
                border-radius: 18px;
                border: 1px solid rgba(148, 163, 184, 40);
            }
            QPushButton#SendButton, QPushButton#ReceiveButton {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #6366f1, stop:1 #06b6d4);
                color: #f9fafb;
                padding: 10px 32px;
                border-radius: 20px;
                font-size: 15px;
            }
            QPushButton#SendButton:hover, QPushButton#ReceiveButton:hover {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #818cf8, stop:1 #22c55e);
            }
            QPushButton#SendButton:pressed, QPushButton#ReceiveButton:pressed {
                background-color: #4338ca;
            }
            QListWidget#DevicesList {
                background-color: #020617;
                color: #e5e7eb;
                border-radius: 12px;
                padding: 6px;
                border: 1px solid rgba(148, 163, 184, 50);
            }
            QProgressBar {
                background-color: #020617;
                border-radius: 999px;
                color: #e5e7eb;
                text-align: center;
                border: 1px solid rgba(148, 163, 184, 60);
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #22c55e, stop:1 #a3e635);
                border-radius: 999px;
            }
            QLabel {
                color: #e5e7eb;
            }
            QPushButton {
                background-color: #111827;
                color: #e5e7eb;
                border-radius: 16px;
                padding: 8px 18px;
            }
            QPushButton:hover {
                background-color: #1f2937;
            }
            QPushButton:pressed {
                background-color: #020617;
            }
            #HistoryCard {
                background-color: #020617;
            }
            """
        )


def main() -> None:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.resize(800, 600)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
