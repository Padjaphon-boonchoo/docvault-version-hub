"""Runtime configuration for docvault-version-hub."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = PACKAGE_ROOT / "data" / "vault.db"
DEFAULT_DEMO_DIR = PACKAGE_ROOT / "data" / "demo_workspace"


@dataclass(frozen=True)
class Settings:
    """Configuration for DocVault SQLite registry and scanner."""

    db_path: Path = DEFAULT_DB_PATH
    max_file_bytes: int = 15 * 1024 * 1024  # 15 MB safety cap

    @classmethod
    def from_env(cls, *, db_path_override: Path | None = None) -> Settings:
        raw_db = os.getenv("DOCVAULT_DB_PATH")
        db_path = db_path_override or (Path(raw_db) if raw_db else DEFAULT_DB_PATH)
        return cls(db_path=db_path)
