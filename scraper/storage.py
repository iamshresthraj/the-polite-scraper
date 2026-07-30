"""
storage.py
==========
Persists clean records to disk.

Two output formats
------------------
1. JSON Lines (.jsonl)  – one JSON object per line; append-friendly, 
                          streaming-safe, ideal for RAG ingestion pipelines.
2. CSV (.csv)           – tabular, human-readable; useful for quick inspection.

The Storage class keeps both files in sync, writing each record once to both.
"""

import csv
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .cleaner import SCHEMA_FIELDS

logger = logging.getLogger(__name__)

_DEFAULT_OUTPUT_DIR = Path("output")


class Storage:
    """
    Manages JSONL and CSV output files.

    Parameters
    ----------
    output_dir : str | Path
        Directory where output files are written.  Created if it does not exist.
    run_name : str | None
        Optional label embedded in filenames (e.g., "books_scrape").
        Defaults to a UTC timestamp.
    """

    def __init__(
        self,
        output_dir: str | Path = _DEFAULT_OUTPUT_DIR,
        run_name: Optional[str] = None,
    ):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        tag = run_name or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self._jsonl_path = self.output_dir / f"{tag}.jsonl"
        self._csv_path = self.output_dir / f"{tag}.csv"

        # CSV writer setup
        self._csv_file = open(self._csv_path, "w", newline="", encoding="utf-8")
        self._csv_writer = csv.DictWriter(
            self._csv_file, fieldnames=list(SCHEMA_FIELDS)
        )
        self._csv_writer.writeheader()

        # JSONL file (append mode so interrupted runs can be resumed)
        self._jsonl_file = open(self._jsonl_path, "a", encoding="utf-8")

        self._count = 0
        logger.info("Storage initialised → %s  &  %s", self._jsonl_path, self._csv_path)

    # ── Public ────────────────────────────────────────────────────────────────

    def save(self, record: dict) -> None:
        """
        Stamp *record* with the current UTC time and write to both files.
        """
        record = dict(record)  # shallow copy – do not mutate caller's dict
        record["scraped_at"] = datetime.now(timezone.utc).isoformat()

        # JSONL
        self._jsonl_file.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._jsonl_file.flush()

        # CSV (only schema fields, in order)
        self._csv_writer.writerow(
            {k: record.get(k, "") for k in SCHEMA_FIELDS}
        )
        self._csv_file.flush()

        self._count += 1
        logger.debug("Saved record #%d: %s", self._count, record.get("title", "?"))

    @property
    def count(self) -> int:
        return self._count

    @property
    def jsonl_path(self) -> Path:
        return self._jsonl_path

    @property
    def csv_path(self) -> Path:
        return self._csv_path

    def close(self) -> None:
        self._jsonl_file.close()
        self._csv_file.close()
        logger.info(
            "Storage closed. %d record(s) written to:\n  %s\n  %s",
            self._count,
            self._jsonl_path,
            self._csv_path,
        )

    # ── Context manager ───────────────────────────────────────────────────────

    def __enter__(self) -> "Storage":
        return self

    def __exit__(self, *_) -> None:
        self.close()
