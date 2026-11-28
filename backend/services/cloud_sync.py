"""Optional Hugging Face Dataset sync for persistent library storage on free cloud hosts."""
from __future__ import annotations

import gc
import logging
import os
import sqlite3
import tempfile
import threading
from pathlib import Path
from typing import Optional

from backend.database import DB_PATH, STORAGE_DIR, ensure_storage_dirs

logger = logging.getLogger(__name__)

_SYNC_LOCK = threading.Lock()
_FETCH_LOCK = threading.Lock()


def _get_hf_config() -> tuple[str, str]:
    repo = (os.environ.get("HF_DATASET_REPO") or "").strip()
    token = (os.environ.get("HF_TOKEN") or "").strip()
    return repo, token


def is_sync_enabled() -> bool:
    """Return True when both HF_DATASET_REPO and HF_TOKEN are configured."""
    repo, token = _get_hf_config()
    return bool(repo and token)


def _background_warm_sync(repo: str, token: str) -> None:
    """Warm-download remaining PDFs/diagrams/crops in background with low concurrency."""
    try:
        from huggingface_hub import snapshot_download

        snapshot_download(
            repo_id=repo,
            repo_type="dataset",
            token=token,
            local_dir=str(STORAGE_DIR),
            max_workers=2,
        )
        logger.info("Background warm-sync complete for HF Dataset %s", repo)
    except Exception as exc:
        logger.warning("HF Dataset background warm-sync failed for %s: %s", repo, exc)
    finally:
        gc.collect()


def sync_down_on_startup() -> bool:
    """Restore SQLite DB immediately (<1s) and warm-sync media in background."""
    repo, token = _get_hf_config()
    if not (repo and token):
        return False
    ensure_storage_dirs()
    try:
        from huggingface_hub import hf_hub_download

        hf_hub_download(
            repo_id=repo,
            repo_type="dataset",
            filename="jee_cbt.db",
            token=token,
            local_dir=str(STORAGE_DIR),
        )
        logger.info("Restored jee_cbt.db from HF Dataset %s", repo)
        threading.Thread(target=_background_warm_sync, args=(repo, token), daemon=True).start()
        return True
    except Exception as exc:
        logger.warning("HF Dataset startup DB sync skipped/failed for %s: %s", repo, exc)
        return False


def ensure_remote_file(rel_path: str) -> Optional[Path]:
    """Return local file path, fetching on-demand from HF Dataset if missing."""
    clean_rel = rel_path.lstrip("/").replace("\\", "/")
    if not clean_rel or ".." in Path(clean_rel).parts:
        return None
    local_path = (STORAGE_DIR / clean_rel).resolve()
    if not str(local_path).startswith(str(STORAGE_DIR.resolve())):
        return None
    if local_path.is_file():
        return local_path

    repo, token = _get_hf_config()
    if not (repo and token):
        return None

    with _FETCH_LOCK:
        if local_path.is_file():
            return local_path
        try:
            from huggingface_hub import hf_hub_download

            downloaded = hf_hub_download(
                repo_id=repo,
                repo_type="dataset",
                filename=clean_rel,
                token=token,
                local_dir=str(STORAGE_DIR),
            )
            p = Path(downloaded)
            return p if p.is_file() else None
        except Exception:
            return None


def _backup_sqlite_to_temp(temp_dir: Path) -> Path:
    """Safely snapshot SQLite DB using SQLite online backup API."""
    dst_path = temp_dir / "jee_cbt.db"
    src = sqlite3.connect(str(DB_PATH))
    dst = sqlite3.connect(str(dst_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dst_path


def _upload_test_worker(test_id: Optional[str], deleted: bool) -> None:
    repo, token = _get_hf_config()
    if not (repo and token):
        return
    with _SYNC_LOCK:
        try:
            from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi

            api = HfApi(token=token)
            ops = []
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                if DB_PATH.exists():
                    db_snap = _backup_sqlite_to_temp(tmp_path)
                    ops.append(CommitOperationAdd(path_in_repo="jee_cbt.db", path_or_fileobj=str(db_snap)))

                if test_id:
                    if deleted:
                        for prefix in (f"pdfs/{test_id}.pdf", f"pdfs/{test_id}_key.pdf", f"diagrams/{test_id}/", f"crops/{test_id}/"):
                            ops.append(CommitOperationDelete(path_in_repo=prefix))
                    else:
                        for pdf_name in (f"{test_id}.pdf", f"{test_id}_key.pdf"):
                            local_pdf = STORAGE_DIR / "pdfs" / pdf_name
                            if local_pdf.is_file():
                                ops.append(CommitOperationAdd(path_in_repo=f"pdfs/{pdf_name}", path_or_fileobj=str(local_pdf)))
                        for folder_name in ("diagrams", "crops"):
                            local_dir = STORAGE_DIR / folder_name / test_id
                            if local_dir.is_dir():
                                for fpath in sorted(local_dir.rglob("*")):
                                    if fpath.is_file():
                                        rel = fpath.relative_to(STORAGE_DIR).as_posix()
                                        ops.append(CommitOperationAdd(path_in_repo=rel, path_or_fileobj=str(fpath)))

                if ops:
                    msg = f"Sync library ({'delete ' + test_id if deleted and test_id else test_id or 'db'})"
                    api.create_commit(
                        repo_id=repo,
                        repo_type="dataset",
                        operations=ops,
                        commit_message=msg,
                    )
        except Exception as exc:
            logger.warning("HF Dataset background sync failed: %s", exc)
        finally:
            gc.collect()


def schedule_sync_up(test_id: Optional[str] = None, deleted: bool = False) -> None:
    """Persist DB and optional test files to HF Dataset in a background thread."""
    if not is_sync_enabled():
        return
    t = threading.Thread(target=_upload_test_worker, args=(test_id, deleted), daemon=True)
    t.start()


def push_full_library() -> int:
    """Upload the entire local STORAGE_DIR (DB, pdfs, diagrams, crops) to HF Dataset."""
    repo, token = _get_hf_config()
    if not (repo and token):
        raise RuntimeError("HF_DATASET_REPO and HF_TOKEN environment variables are required.")
    from huggingface_hub import CommitOperationAdd, HfApi

    api = HfApi(token=token)
    api.create_repo(repo_id=repo, repo_type="dataset", exist_ok=True, private=False)

    ops = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        if DB_PATH.exists():
            db_snap = _backup_sqlite_to_temp(tmp_path)
            ops.append(CommitOperationAdd(path_in_repo="jee_cbt.db", path_or_fileobj=str(db_snap)))

        for folder in ("pdfs", "diagrams", "crops"):
            fdir = STORAGE_DIR / folder
            if not fdir.is_dir():
                continue
            for fpath in sorted(fdir.rglob("*")):
                if fpath.is_file():
                    rel = fpath.relative_to(STORAGE_DIR).as_posix()
                    ops.append(CommitOperationAdd(path_in_repo=rel, path_or_fileobj=str(fpath)))

        if ops:
            api.create_commit(
                repo_id=repo,
                repo_type="dataset",
                operations=ops,
                commit_message=f"Seed JEE CBT library ({len(ops)} files)",
            )
    return len(ops)
