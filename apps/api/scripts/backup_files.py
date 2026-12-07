"""Copy every stored file that one database refers to, and prove the copy.

Reads only: nothing in the database or in storage is changed or deleted. The folder layout is
``<dest>/<bucket>/<key>``, the same as ``mc mirror``, so the restore steps are the same.

    uv run python scripts/backup_files.py --database edutoon --dest E:/backup/files
    uv run python scripts/backup_files.py --dest E:/backup/files --verify-only

Each copy is checked against the size the database recorded and, for uploaded sources, against
the recorded SHA-256. ``files-manifest.json`` lists every file with its SHA-256, so the copy can
be checked again later, on another computer, without the application running (``--verify-only``).
Files that are stored but not referred to by this database are not copied.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from edutoon.core.config import get_settings
from edutoon.providers.storage import ObjectNotFoundError, Storage, get_storage_client

MANIFEST = "files-manifest.json"

# One row per stored file: what it is, where it is, and what the database says about it.
REFERENCES = """
SELECT 'source' AS kind, storage_bucket AS bucket, storage_key AS key,
       byte_size AS size, checksum_sha256 AS sha256 FROM uploaded_sources
UNION ALL
SELECT 'video', storage_bucket, storage_key, byte_size, NULL FROM render_outputs
UNION ALL
SELECT 'scene', storage_bucket, storage_key, byte_size, NULL FROM render_chunks
UNION ALL
SELECT 'narration', storage_bucket, storage_key, NULL, NULL FROM script_segment_audio
UNION ALL
SELECT 'training', video_bucket, video_key, video_byte_size, NULL FROM training_modules
"""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


async def references(database: str) -> list[dict[str, Any]]:
    url = make_url(get_settings().DATABASE_DIRECT_URL).set(database=database)
    engine = create_async_engine(url.render_as_string(hide_password=False), poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            rows = (await connection.execute(text(REFERENCES))).mappings().all()
    finally:
        await engine.dispose()
    unique: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if row["bucket"] and row["key"]:
            unique.setdefault((row["bucket"], row["key"]), dict(row))
    return [unique[name] for name in sorted(unique)]


def target_for(dest: Path, bucket: str, key: str) -> Path:
    target = (dest / bucket / key).resolve()
    if not target.is_relative_to(dest.resolve()):
        raise ValueError(f"Refusing a storage key that leaves the backup folder: {bucket}/{key}")
    return target


async def copy(storage: Storage, dest: Path, items: list[dict[str, Any]]) -> dict[str, Any]:
    copied: list[dict[str, Any]] = []
    problems: list[str] = []
    for number, item in enumerate(items, 1):
        name = f"{item['bucket']}/{item['key']}"
        target = target_for(dest, item["bucket"], item["key"])
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            stored = await storage.object_size(bucket=item["bucket"], key=item["key"])
            await storage.download_file(bucket=item["bucket"], key=item["key"], dest=target)
        except ObjectNotFoundError:
            problems.append(f"missing in storage: {item['kind']} {name}")
            continue
        size, digest = target.stat().st_size, sha256_of(target)
        if size != stored or (item["size"] is not None and size != item["size"]):
            problems.append(f"size differs: {item['kind']} {name}")
        if item["sha256"] and digest != str(item["sha256"]).strip().lower():
            problems.append(f"checksum differs: {item['kind']} {name}")
        copied.append({"kind": item["kind"], "path": name, "size": size, "sha256": digest})
        if number % 500 == 0:
            print(f"  {number}/{len(items)} files", flush=True)
    return {"files": copied, "problems": problems}


def verify(dest: Path) -> int:
    manifest = json.loads((dest / MANIFEST).read_text(encoding="utf-8"))
    bad = 0
    for entry in manifest["files"]:
        path = dest / entry["path"]
        if not path.is_file() or sha256_of(path) != entry["sha256"]:
            print(f"BAD: {entry['path']}")
            bad += 1
    print(f"verified {len(manifest['files']) - bad} of {len(manifest['files'])} files")
    if manifest["problems"]:
        print(f"{len(manifest['problems'])} problem(s) were recorded when the copy was made")
    return 1 if bad or manifest["problems"] else 0


async def run(database: str, dest: Path) -> int:
    settings = get_settings()
    storage = get_storage_client(
        endpoint_url=settings.STORAGE_ENDPOINT_URL,
        access_key_id=settings.STORAGE_ACCESS_KEY_ID,
        secret_access_key=settings.STORAGE_SECRET_ACCESS_KEY,
    )
    items = await references(database)
    known = sum(item["size"] or 0 for item in items)
    print(f"{len(items)} files referred to by {database} (at least {known / 1e6:.0f} MB)")
    result = await copy(storage, dest, items)
    result["database"] = database
    dest.mkdir(parents=True, exist_ok=True)
    (dest / MANIFEST).write_text(json.dumps(result, indent=1), encoding="utf-8")
    total = sum(entry["size"] for entry in result["files"])
    print(f"copied {len(result['files'])} files, {total / 1e6:.1f} MB")
    for problem in result["problems"][:20]:
        print(f"PROBLEM: {problem}")
    print(f"{len(result['problems'])} problem(s)")
    return 1 if result["problems"] else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--database", default="edutoon")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.verify_only:
        return verify(args.dest)
    return asyncio.run(run(args.database, args.dest))


if __name__ == "__main__":
    sys.exit(main())
