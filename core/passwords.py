from __future__ import annotations

import json
import os
from pathlib import Path


class PasswordManager:
    def __init__(self, bot_data_dir: Path):
        self._bot_data_dir = bot_data_dir

    def get_pdf_passwords(self) -> list[str]:
        collected: list[str] = []

        env_value = os.getenv("BOT_PDF_PASSWORDS", "")
        if env_value.strip():
            collected.extend([item.strip() for item in env_value.split(",") if item.strip()])

        secrets_path = self._bot_data_dir / "secrets.json"
        if secrets_path.exists():
            try:
                with secrets_path.open("r", encoding="utf-8") as file:
                    data = json.load(file)
                values = data.get("pdf_passwords", [])
                if isinstance(values, list):
                    collected.extend([str(value).strip() for value in values if str(value).strip()])
            except Exception:
                pass

        unique: list[str] = []
        seen: set[str] = set()
        for password in collected:
            if password not in seen:
                unique.append(password)
                seen.add(password)
        return unique
