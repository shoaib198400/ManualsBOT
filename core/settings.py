from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import shutil

import yaml


DEFAULT_CONFIG: dict[str, Any] = {
    "manuals_dir": r"C:\Users\PC\Desktop\MANUALS",
    "bot_data_dir": r"C:\ManpowerAutomation\BotData",
    "avatar_image_path": r"C:\ManpowerAutomation\BotData\assets\robot.jpg",
    "performance": {
        "mode": "cpu",
        "embedding_batch_size": 32,
    },
    "retrieval": {
        "top_k": 5,
    },
    "embedding": {
        "model_name": "sentence-transformers/all-MiniLM-L6-v2",
    },
    "llm": {
        "provider": "mock",
        "openai": {
            "model": "gpt-4o-mini",
            "temperature": 0.2,
        },
        "ollama": {
            "base_url": "http://localhost:11434",
            "model": "llama3.1",
            "temperature": 0.2,
        },
    },
}


@dataclass
class Settings:
    project_root: Path
    config_path: Path
    manuals_dir: Path
    bot_data_dir: Path
    avatar_image_path: Path
    performance_mode: str
    embedding_batch_size: int
    top_k: int
    embedding_model_name: str
    llm_provider: str
    llm_openai: dict[str, Any]
    llm_ollama: dict[str, Any]

    @property
    def index_dir(self) -> Path:
        return self.bot_data_dir / "index"

    @property
    def logs_dir(self) -> Path:
        return self.bot_data_dir / "logs"

    @property
    def cache_dir(self) -> Path:
        return self.bot_data_dir / "cache"

    @property
    def temp_dir(self) -> Path:
        return self.bot_data_dir / "temp"

    @property
    def demo_manuals_dir(self) -> Path:
        return self.bot_data_dir / "demo_manuals"

    @property
    def assets_dir(self) -> Path:
        return self.bot_data_dir / "assets"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _ensure_dirs(settings: Settings) -> None:
    for path in [
        settings.bot_data_dir,
        settings.index_dir,
        settings.logs_dir,
        settings.cache_dir,
        settings.temp_dir,
        settings.demo_manuals_dir,
        settings.assets_dir,
    ]:
        path.mkdir(parents=True, exist_ok=True)

    if not settings.avatar_image_path.exists():
        project_assets = settings.project_root / "assets"
        candidates = [
            project_assets / "robot.jpg",
            project_assets / "robot.png",
            project_assets / "robot.jpg.png",
        ]
        for candidate in candidates:
            if candidate.exists():
                settings.avatar_image_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(candidate, settings.avatar_image_path)
                break


def load_settings(config_path: str | Path | None = None) -> Settings:
    project_root = Path(__file__).resolve().parent.parent
    resolved_config = Path(config_path) if config_path else project_root / "config" / "config.yaml"

    config_data: dict[str, Any] = {}
    if resolved_config.exists():
        with resolved_config.open("r", encoding="utf-8") as file:
            config_data = yaml.safe_load(file) or {}

    merged = _deep_merge(DEFAULT_CONFIG, config_data)

    settings = Settings(
        project_root=project_root,
        config_path=resolved_config,
        manuals_dir=Path(merged["manuals_dir"]),
        bot_data_dir=Path(merged["bot_data_dir"]),
        avatar_image_path=Path(merged["avatar_image_path"]),
        performance_mode=str(merged["performance"]["mode"]).lower(),
        embedding_batch_size=int(merged["performance"]["embedding_batch_size"]),
        top_k=int(merged["retrieval"]["top_k"]),
        embedding_model_name=str(merged["embedding"]["model_name"]),
        llm_provider=str(merged["llm"]["provider"]).lower(),
        llm_openai=dict(merged["llm"]["openai"]),
        llm_ollama=dict(merged["llm"]["ollama"]),
    )
    _ensure_dirs(settings)
    return settings
