from __future__ import annotations

import argparse
from pathlib import Path


PROJECT_FILES = [
    "app/__init__.py",
    "app/avatar_widget.py",
    "app/workers.py",
    "app/main.py",
    "core/__init__.py",
    "core/settings.py",
    "core/logging_utils.py",
    "core/utils.py",
    "core/passwords.py",
    "core/parsers.py",
    "core/indexer.py",
    "core/retriever.py",
    "core/llm.py",
    "core/chat_engine.py",
    "config/config.yaml",
    "config/prompt_template.txt",
    "requirements.txt",
    "README_SETUP.md",
    ".gitignore",
]


def write_project(source_root: Path, output_root: Path) -> None:
    for rel in PROJECT_FILES:
        source_file = source_root / rel
        target_file = output_root / rel

        if not source_file.exists():
            raise FileNotFoundError(f"Template file missing: {source_file}")

        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(source_file.read_text(encoding="utf-8"), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate HPCL Integrated Assistant project files.")
    parser.add_argument(
        "--output",
        default=".",
        help="Output directory where project structure should be created (default: current directory).",
    )
    args = parser.parse_args()

    source_root = Path(__file__).resolve().parent
    output_root = Path(args.output).resolve()
    output_root.mkdir(parents=True, exist_ok=True)

    write_project(source_root, output_root)
    print(f"Project files generated at: {output_root}")


if __name__ == "__main__":
    main()
