from __future__ import annotations

from typing import Any

from PySide6.QtCore import QThread, Signal

from core.chat_engine import ChatEngine
from core.indexer import IndexManager, IndexStats


class IndexWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, manager: IndexManager):
        super().__init__()
        self.manager = manager

    def run(self) -> None:
        try:
            stats = self.manager.index_manuals()
            self.completed.emit(stats)
        except Exception as ex:
            self.failed.emit(str(ex))


class QueryWorker(QThread):
    token = Signal(str)
    status = Signal(str)
    finished_payload = Signal(object)
    failed = Signal(str)

    def __init__(self, engine: ChatEngine, question: str):
        super().__init__()
        self.engine = engine
        self.question = question

    def run(self) -> None:
        try:
            payload: dict[str, Any] = {"followups": []}
            for event in self.engine.ask_stream(self.question):
                event_type = event.get("type")
                if event_type == "token":
                    self.token.emit(event.get("value", ""))
                elif event_type == "status":
                    self.status.emit(event.get("message", ""))
                elif event_type == "done":
                    payload = event
            self.finished_payload.emit(payload)
        except Exception as ex:
            self.failed.emit(str(ex))
