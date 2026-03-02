from __future__ import annotations

from pathlib import Path
from typing import Any, Generator

from core.llm import ProviderFactory
from core.retriever import RetrievalHit, Retriever
from core.settings import Settings


class ChatEngine:
    def __init__(self, settings: Settings, logger: Any):
        self.settings = settings
        self.logger = logger
        self.retriever = Retriever(settings)
        self.provider = ProviderFactory.create(settings)

        prompt_file = self.settings.project_root / "config" / "prompt_template.txt"
        self.prompt_template = prompt_file.read_text(encoding="utf-8") if prompt_file.exists() else "{context}\n\nQ: {question}"

    def _format_context(self, hits: list[RetrievalHit]) -> str:
        blocks: list[str] = []
        for index, hit in enumerate(hits, start=1):
            meta = hit.metadata
            locator = f"page {meta['page']}" if meta.get("page") else meta.get("section") or "section N/A"
            blocks.append(
                f"[S{index}] {meta.get('file_name')} ({locator})\n"
                f"{meta.get('text', '')[:1000]}"
            )
        return "\n\n".join(blocks)

    def _format_citations(self, hits: list[RetrievalHit]) -> str:
        lines: list[str] = []
        seen: set[str] = set()
        for hit in hits:
            meta = hit.metadata
            locator = f"page {meta['page']}" if meta.get("page") else (meta.get("section") or "section N/A")
            key = f"{meta.get('file_name')} | {locator}"
            if key in seen:
                continue
            seen.add(key)
            lines.append(f"- {meta.get('file_name')} ({locator})")
        return "\n".join(lines)

    def _follow_ups(self, hits: list[RetrievalHit]) -> list[str]:
        topics: list[str] = []
        for hit in hits[:5]:
            section = hit.metadata.get("section") or hit.metadata.get("file_name")
            if section and section not in topics:
                topics.append(section)

        suggestions = [
            f"Can you share the step-by-step procedure under '{topic}'?" for topic in topics[:3]
        ]
        suggestions.extend(
            [
                "What are the related safety precautions for this operation?",
                "What checks should be recorded in the shift log?",
            ]
        )
        return suggestions[:5]

    def ask_stream(self, question: str) -> Generator[dict[str, Any], None, None]:
        yield {"type": "status", "message": "Searching manuals..."}
        hits = self.retriever.search(question, top_k=self.settings.top_k)

        if not hits:
            response = (
                "Not available in manuals.\n\n"
                "Clarifying questions:\n"
                "1) Which equipment or process area is this about?\n"
                "2) Do you need SOP steps, troubleshooting, or safety limits?"
            )
            for part in response.split(" "):
                yield {"type": "token", "value": part + " "}
            yield {
                "type": "done",
                "followups": [
                    "Which manual name should I search first?",
                    "Do you want startup, shutdown, or maintenance guidance?",
                    "Should I narrow by document type such as PDF or DOCX?",
                ],
            }
            return

        context = self._format_context(hits)
        prompt = self.prompt_template.format(context=context, question=question)

        yield {"type": "status", "message": "Generating grounded response..."}
        try:
            for token in self.provider.stream_answer(prompt):
                yield {"type": "token", "value": token}
        except Exception as ex:
            self.logger.exception("LLM provider error")
            fallback = (
                "Provider unavailable. Returning conservative extractive answer from manuals:\n\n"
                + context[:1500]
            )
            for token in fallback.split(" "):
                yield {"type": "token", "value": token + " "}

        citations = self._format_citations(hits)
        tail = f"\n\nCitations:\n{citations}"
        for token in tail.split(" "):
            yield {"type": "token", "value": token + " "}

        yield {"type": "done", "followups": self._follow_ups(hits)}
