from __future__ import annotations

import sys
from datetime import datetime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.avatar_widget import AvatarWidget
from app.workers import IndexWorker, QueryWorker
from core.chat_engine import ChatEngine
from core.indexer import IndexManager, IndexStats
from core.logging_utils import setup_logger
from core.settings import load_settings


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HPCL Integrated Assistant")
        self.resize(1200, 760)

        self.settings = load_settings()
        self.logger = setup_logger(self.settings)
        self.index_manager = IndexManager(self.settings, self.logger)
        self.chat_engine = ChatEngine(self.settings, self.logger)

        self._query_worker: QueryWorker | None = None
        self._index_worker: IndexWorker | None = None

        self._build_ui()
        self._apply_theme()
        self._load_last_status()

    def _apply_theme(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background-color: #0f172a;
                color: #e2e8f0;
                font-family: Segoe UI;
                font-size: 12px;
            }
            QLabel {
                color: #cbd5e1;
                font-weight: 600;
            }
            QTextEdit {
                background-color: #111827;
                border: 1px solid #334155;
                border-radius: 12px;
                padding: 8px;
                color: #e2e8f0;
            }
            QLineEdit {
                background-color: #0b1220;
                border: 1px solid #334155;
                border-radius: 10px;
                padding: 10px;
                color: #e2e8f0;
            }
            QPushButton {
                background-color: #2563eb;
                color: white;
                border: none;
                border-radius: 10px;
                padding: 9px 14px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
            QPushButton:disabled {
                background-color: #475569;
                color: #cbd5e1;
            }
            QFrame#SideCard {
                background-color: #111827;
                border: 1px solid #334155;
                border-radius: 14px;
            }
            QFrame#ComposerCard {
                background-color: #111827;
                border: 1px solid #334155;
                border-radius: 12px;
            }
            """
        )

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)

        outer = QHBoxLayout(root)

        left_col = QVBoxLayout()
        right_col = QVBoxLayout()
        outer.addLayout(left_col, 3)
        outer.addLayout(right_col, 2)

        self.chat_history = QTextEdit()
        self.chat_history.setReadOnly(True)
        self.chat_history.setPlaceholderText("Chat history appears here...")

        composer_card = QFrame()
        composer_card.setObjectName("ComposerCard")
        composer_card.setMinimumHeight(72)
        composer_row = QHBoxLayout(composer_card)
        composer_row.setContentsMargins(10, 10, 10, 10)
        composer_row.setSpacing(8)

        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("Type operational question...")
        self.input_box.returnPressed.connect(self._send_question)
        self.input_box.setMinimumHeight(44)

        self.send_button = QPushButton("Send")
        self.send_button.clicked.connect(self._send_question)
        self.send_button.setMinimumHeight(44)
        self.send_button.setMinimumWidth(90)

        self.reindex_button = QPushButton("Re-index")
        self.reindex_button.clicked.connect(self._run_indexing)
        self.reindex_button.setMinimumHeight(44)
        self.reindex_button.setMinimumWidth(100)

        composer_row.addWidget(self.input_box, 1)
        composer_row.addWidget(self.send_button)
        composer_row.addWidget(self.reindex_button)

        left_col.addWidget(QLabel("Chat"))
        left_col.addWidget(self.chat_history, 1)
        left_col.addWidget(composer_card, 0)

        side_card = QFrame()
        side_card.setObjectName("SideCard")
        side_layout = QVBoxLayout(side_card)

        self.avatar = AvatarWidget(self.settings.avatar_image_path)
        side_layout.addWidget(QLabel("Robot Avatar"))
        side_layout.addWidget(self.avatar)

        self.status_label = QLabel("Status: Idle")
        self.files_label = QLabel("Files Indexed: 0")
        self.chunks_label = QLabel("Chunks: 0")
        self.locked_label = QLabel("Locked Files: 0")
        self.last_run_label = QLabel("Last Run: Never")

        side_layout.addWidget(QLabel("Index Status"))
        side_layout.addWidget(self.status_label)
        side_layout.addWidget(self.files_label)
        side_layout.addWidget(self.chunks_label)
        side_layout.addWidget(self.locked_label)
        side_layout.addWidget(self.last_run_label)
        right_col.addWidget(side_card)
        right_col.addStretch(1)

        self.input_box.textChanged.connect(self._on_typing)
        self._typing_timer = QTimer(self)
        self._typing_timer.setSingleShot(True)
        self._typing_timer.timeout.connect(lambda: self.avatar.set_state("idle"))

    def _append_chat(self, role: str, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        role_color = "#60a5fa" if role == "You" else "#34d399" if role == "Assistant" else "#fbbf24"
        bubble = (
            f"<div style='margin:6px 0;padding:10px;border-radius:12px;background:#0b1220;border:1px solid #334155;'>"
            f"<span style='color:{role_color};font-weight:700;'>[{stamp}] {role}</span><br>{text}</div>"
        )
        self.chat_history.append(bubble)

    def _on_typing(self) -> None:
        if self.input_box.text().strip():
            self.avatar.set_state("typing")
            self._typing_timer.start(600)

    def _load_last_status(self) -> None:
        stats = self.index_manager.read_last_stats()
        if stats:
            self._apply_stats(stats)
        else:
            self.status_label.setText("Status: Initial indexing...")
            QTimer.singleShot(200, self._run_indexing)

    def _apply_stats(self, stats: IndexStats) -> None:
        source_tag = "Demo" if stats.demo_mode else "Manuals"
        self.status_label.setText(f"Status: Ready ({source_tag})")
        self.files_label.setText(f"Files Indexed: {stats.files_total} (new/changed: {stats.files_indexed}, skipped: {stats.files_skipped})")
        self.chunks_label.setText(f"Chunks: {stats.chunks_total}")
        self.locked_label.setText(f"Locked Files: {stats.locked_files}")
        self.last_run_label.setText(f"Last Run: {stats.last_run_time}")

    def _run_indexing(self) -> None:
        if self._index_worker and self._index_worker.isRunning():
            return

        self.avatar.set_state("thinking")
        self.status_label.setText("Status: Indexing...")
        self._append_chat("System", "Indexing started in background.")

        self._index_worker = IndexWorker(self.index_manager)
        self._index_worker.completed.connect(self._on_index_done)
        self._index_worker.failed.connect(self._on_index_failed)
        self._index_worker.start()

    def _on_index_done(self, stats: IndexStats) -> None:
        self.avatar.set_state("idle")
        self._apply_stats(stats)
        mode_note = "Demo documents" if stats.demo_mode else "manuals directory"
        self._append_chat("System", f"Indexing completed using {mode_note}.")

    def _on_index_failed(self, error: str) -> None:
        self.avatar.set_state("idle")
        self.status_label.setText("Status: Indexing failed")
        QMessageBox.critical(self, "Indexing Error", error)

    def _set_controls_enabled(self, enabled: bool) -> None:
        self.send_button.setEnabled(enabled)
        self.reindex_button.setEnabled(enabled)
        self.input_box.setEnabled(True)

    def _send_question(self) -> None:
        question = self.input_box.text().strip()
        if not question:
            return
        if self._query_worker and self._query_worker.isRunning():
            return

        self._append_chat("You", question)
        self.input_box.clear()
        self._append_chat("Assistant", "")

        self.avatar.set_state("thinking")
        self.status_label.setText("Status: Searching manuals...")
        self._set_controls_enabled(False)

        self._query_worker = QueryWorker(self.chat_engine, question)
        self._query_worker.status.connect(self._on_query_status)
        self._query_worker.token.connect(self._on_query_token)
        self._query_worker.finished_payload.connect(self._on_query_done)
        self._query_worker.failed.connect(self._on_query_failed)
        self._query_worker.start()

    def _on_query_status(self, message: str) -> None:
        self.status_label.setText(f"Status: {message}")
        if "Generating" in message:
            self.avatar.set_state("speaking")
        else:
            self.avatar.set_state("thinking")

    def _on_query_token(self, token: str) -> None:
        cursor = self.chat_history.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(token)
        self.chat_history.setTextCursor(cursor)
        self.chat_history.ensureCursorVisible()

    def _on_query_done(self, payload: dict) -> None:
        self.avatar.set_state("idle")
        self.status_label.setText("Status: Ready")
        self._set_controls_enabled(True)

        followups = payload.get("followups") or []
        if followups:
            self.chat_history.append("\n<b>Suggested follow-up questions:</b>")
            for item in followups:
                self.chat_history.append(f"- {item}")

    def _on_query_failed(self, error: str) -> None:
        self.avatar.set_state("idle")
        self.status_label.setText("Status: Query failed")
        self._set_controls_enabled(True)
        QMessageBox.critical(self, "Query Error", error)


def main() -> None:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
