"""Versioned prompt loading. Prompt text lives in markdown files, not in code."""

from __future__ import annotations

from pathlib import Path

_PROMPT_DIR = Path(__file__).parent


def available_versions() -> list[str]:
    return sorted(p.stem.removeprefix("system_") for p in _PROMPT_DIR.glob("system_*.md"))


def load_system_prompt(version: str = "v1") -> str:
    path = _PROMPT_DIR / f"system_{version}.md"
    if not path.exists():
        raise FileNotFoundError(
            f"Unknown prompt version '{version}'. Available: {available_versions()}"
        )
    return path.read_text(encoding="utf-8").strip()
