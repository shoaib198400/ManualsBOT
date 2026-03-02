from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from typing import Generator

import requests
from openai import OpenAI

from core.settings import Settings


class BaseProvider(ABC):
    @abstractmethod
    def stream_answer(self, prompt: str) -> Generator[str, None, None]:
        raise NotImplementedError


class OpenAIProvider(BaseProvider):
    def __init__(self, settings: Settings):
        self.settings = settings
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        self.client = OpenAI(api_key=api_key)

    def stream_answer(self, prompt: str) -> Generator[str, None, None]:
        model = self.settings.llm_openai.get("model", "gpt-4o-mini")
        temperature = float(self.settings.llm_openai.get("temperature", 0.2))

        stream = self.client.chat.completions.create(
            model=model,
            temperature=temperature,
            stream=True,
            messages=[
                {"role": "system", "content": "You are a careful operations assistant."},
                {"role": "user", "content": prompt},
            ],
        )

        for event in stream:
            delta = event.choices[0].delta.content if event.choices else None
            if delta:
                yield delta


class OllamaProvider(BaseProvider):
    def __init__(self, settings: Settings):
        self.settings = settings

    def stream_answer(self, prompt: str) -> Generator[str, None, None]:
        base_url = self.settings.llm_ollama.get("base_url", "http://localhost:11434")
        model = self.settings.llm_ollama.get("model", "llama3.1")
        temperature = float(self.settings.llm_ollama.get("temperature", 0.2))

        response = requests.post(
            f"{base_url}/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "options": {"temperature": temperature},
                "stream": True,
            },
            stream=True,
            timeout=300,
        )
        response.raise_for_status()

        for raw_line in response.iter_lines():
            if not raw_line:
                continue
            payload = json.loads(raw_line.decode("utf-8"))
            token = payload.get("response", "")
            if token:
                yield token


class MockProvider(BaseProvider):
    def stream_answer(self, prompt: str) -> Generator[str, None, None]:
        safe_text = prompt[:2200]
        message = (
            "Based on the indexed manuals, here is a conservative summary:\n\n"
            f"{safe_text}\n\n"
            "If exact procedure details are needed, verify directly in the cited manual sections."
        )
        for token in message.split(" "):
            yield token + " "
            time.sleep(0.01)


class ProviderFactory:
    @staticmethod
    def create(settings: Settings) -> BaseProvider:
        provider = settings.llm_provider
        if provider == "openai":
            return OpenAIProvider(settings)
        if provider == "ollama":
            return OllamaProvider(settings)
        return MockProvider()
