from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import faiss
import numpy as np
import torch
try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None

from core.parsers import SUPPORTED_EXTENSIONS, parse_document
from core.passwords import PasswordManager
from core.settings import Settings
from core.utils import chunk_text, sha256_of_file


@dataclass
class ChunkRecord:
    text: str
    file_path: str
    file_name: str
    ext: str
    page: int | None
    section: str | None
    chunk_index: int


@dataclass
class IndexStats:
    source_dir: str
    files_total: int
    files_indexed: int
    files_skipped: int
    locked_files: int
    chunks_total: int
    last_run_time: str
    demo_mode: bool


class IndexManager:
    def __init__(self, settings: Settings, logger: Any):
        self.settings = settings
        self.logger = logger
        self.password_manager = PasswordManager(settings.bot_data_dir)

        self.manifest_path = self.settings.index_dir / "manifest.json"
        self.chunks_path = self.settings.index_dir / "chunks.json"
        self.faiss_path = self.settings.index_dir / "vectors.faiss"
        self.stats_path = self.settings.index_dir / "stats.json"

    def _load_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            with path.open("r", encoding="utf-8") as file:
                return json.load(file)
        except Exception:
            return default

    def _save_json(self, path: Path, payload: Any) -> None:
        with path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, ensure_ascii=False)

    def _create_demo_documents(self) -> None:
        self.settings.demo_manuals_dir.mkdir(parents=True, exist_ok=True)

        demo_txt = self.settings.demo_manuals_dir / "demo_operations.txt"
        if not demo_txt.exists():
            demo_txt.write_text(
                (
                    "HPCL Demo Operations Manual\n\n"
                    "Pump startup checklist:\n"
                    "1. Verify lubrication pressure in normal range.\n"
                    "2. Confirm suction valve fully open.\n"
                    "3. Start motor and monitor vibration under threshold.\n"
                    "4. Record flow, pressure, and temperature every 15 minutes.\n\n"
                    "Emergency shutdown:\n"
                    "- Press ESD if pressure exceeds safe limit.\n"
                    "- Inform control room immediately.\n"
                ),
                encoding="utf-8",
            )

        demo_md = self.settings.demo_manuals_dir / "safety_guidelines.md"
        if not demo_md.exists():
            demo_md.write_text(
                (
                    "# Safety Guidance\n\n"
                    "## Work Permit\n"
                    "Hot work requires a valid permit and gas test clearance.\n\n"
                    "## PPE\n"
                    "Mandatory PPE includes helmet, gloves, safety shoes, and goggles.\n"
                ),
                encoding="utf-8",
            )

    def _collect_source_files(self) -> tuple[Path, list[Path], bool]:
        def collect_supported_files(root_dir: Path) -> list[Path]:
            if not root_dir.exists():
                return []
            return [
                path
                for path in root_dir.rglob("*")
                if path.is_file()
                and path.suffix.lower() in SUPPORTED_EXTENSIONS
                and ".venv" not in path.parts
                and "__pycache__" not in path.parts
            ]

        source_dir = self.settings.manuals_dir
        source_files = collect_supported_files(source_dir)

        demo_mode = False
        if not source_files:
            fallback_dir = self.settings.project_root
            fallback_files = collect_supported_files(fallback_dir)
            if fallback_files:
                source_dir = fallback_dir
                source_files = fallback_files
            else:
                demo_mode = True
                self._create_demo_documents()
                source_dir = self.settings.demo_manuals_dir
                source_files = collect_supported_files(source_dir)

        return source_dir, sorted(source_files), demo_mode

    def _build_embeddings(self, records: list[ChunkRecord]) -> np.ndarray:
        if not records:
            return np.array([], dtype=np.float32)

        if SentenceTransformer is None:
            self.logger.warning("Embedding model package unavailable; skipping vector build and using lexical fallback.")
            return np.array([], dtype=np.float32)

        try:
            device = "cuda" if (self.settings.performance_mode == "gpu" and torch.cuda.is_available()) else "cpu"
            model = SentenceTransformer(
                self.settings.embedding_model_name,
                device=device,
                local_files_only=True,
            )
            texts = [record.text for record in records]
            vectors = model.encode(
                texts,
                batch_size=self.settings.embedding_batch_size,
                show_progress_bar=False,
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
            return vectors.astype(np.float32)
        except Exception as ex:
            self.logger.warning("Embedding model load/encode failed; using lexical fallback. Error: %s", ex)
            return np.array([], dtype=np.float32)

    def index_manuals(self) -> IndexStats:
        source_dir, source_files, demo_mode = self._collect_source_files()

        old_manifest = self._load_json(self.manifest_path, {"files": {}})
        old_files_meta: dict[str, dict[str, Any]] = old_manifest.get("files", {})
        old_chunks_raw: list[dict[str, Any]] = self._load_json(self.chunks_path, [])

        old_chunks_by_file: dict[str, list[ChunkRecord]] = {}
        for item in old_chunks_raw:
            file_path = item.get("file_path")
            if not file_path:
                continue
            old_chunks_by_file.setdefault(file_path, []).append(ChunkRecord(**item))

        files_indexed = 0
        files_skipped = 0
        locked_files = 0
        new_manifest_files: dict[str, dict[str, Any]] = {}
        all_records: list[ChunkRecord] = []

        for file_path in source_files:
            file_hash = sha256_of_file(file_path)
            key = str(file_path)
            previous = old_files_meta.get(key)

            unchanged = previous and previous.get("sha256") == file_hash and key in old_chunks_by_file
            if unchanged:
                files_skipped += 1
                new_manifest_files[key] = previous
                all_records.extend(old_chunks_by_file[key])
                continue

            files_indexed += 1
            try:
                parsed_sections, locked = parse_document(file_path, self.password_manager, self.logger)
                if locked:
                    locked_files += 1
                    new_manifest_files[key] = {
                        "sha256": file_hash,
                        "status": "locked",
                        "updated_at": datetime.utcnow().isoformat(),
                    }
                    continue

                file_records: list[ChunkRecord] = []
                for section_item in parsed_sections:
                    parts = chunk_text(section_item.text)
                    for index, part in enumerate(parts):
                        file_records.append(
                            ChunkRecord(
                                text=part,
                                file_path=str(file_path),
                                file_name=file_path.name,
                                ext=file_path.suffix.lower(),
                                page=section_item.page,
                                section=section_item.section,
                                chunk_index=index,
                            )
                        )

                all_records.extend(file_records)
                new_manifest_files[key] = {
                    "sha256": file_hash,
                    "status": "ok",
                    "chunks": len(file_records),
                    "updated_at": datetime.utcnow().isoformat(),
                }
            except Exception as ex:
                self.logger.exception("Indexing error for %s", file_path)
                new_manifest_files[key] = {
                    "sha256": file_hash,
                    "status": "error",
                    "error": str(ex),
                    "updated_at": datetime.utcnow().isoformat(),
                }

        for old_key, old_value in old_files_meta.items():
            if old_key not in new_manifest_files and old_value.get("status") == "locked":
                new_manifest_files[old_key] = old_value

        vectors = self._build_embeddings(all_records)
        if len(all_records) > 0 and vectors.ndim == 2 and vectors.size > 0:
            dimension = vectors.shape[1]
            index = faiss.IndexFlatIP(dimension)
            index.add(vectors)
            faiss.write_index(index, str(self.faiss_path))
        elif self.faiss_path.exists():
            self.faiss_path.unlink()

        self._save_json(self.chunks_path, [asdict(record) for record in all_records])
        self._save_json(
            self.manifest_path,
            {
                "source_dir": str(source_dir),
                "files": new_manifest_files,
                "last_run": datetime.utcnow().isoformat(),
                "demo_mode": demo_mode,
            },
        )

        stats = IndexStats(
            source_dir=str(source_dir),
            files_total=len(source_files),
            files_indexed=files_indexed,
            files_skipped=files_skipped,
            locked_files=locked_files,
            chunks_total=len(all_records),
            last_run_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            demo_mode=demo_mode,
        )
        self._save_json(self.stats_path, asdict(stats))
        return stats

    def read_last_stats(self) -> IndexStats | None:
        payload = self._load_json(self.stats_path, None)
        if not payload:
            return None
        try:
            return IndexStats(**payload)
        except Exception:
            return None
