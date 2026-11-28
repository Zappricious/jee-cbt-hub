"""Seed the Hugging Face Dataset repository with the local curated JEE CBT library."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services.cloud_sync import push_full_library


def main() -> None:
    count = push_full_library()
    print(f"Successfully uploaded {count} library files to Hugging Face Dataset.")


if __name__ == "__main__":
    main()
