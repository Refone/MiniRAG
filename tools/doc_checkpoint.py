"""文档状态 checkpoint：导出 / 导入 Milvus 两集合 + MinIO `minirag` bucket。

用途：把「文档状态」打包成自包含 tar.gz（可发布到 GitHub Release），
`./minirag.py reset-doc <tar.gz>` 用它把文档状态还原到演示基线。

边界（与 MongoDB 用户数据、Milvus 内部数据彻底隔离）：
- 只含 Milvus 的 `minirag_docs` / `minirag_chunks` 两集合（含向量列）。
- 只含 MinIO 的 `minirag` bucket 四个目录（origin-files / final-markdowns /
  chunks-json / markdown-images）。
- 不含 MongoDB（chat_history / token_usage）。
- 不含 Milvus 内部数据（etcd / local / MinIO `a-bucket`），还原时由 Milvus 重建。

用法（宿主机，依赖 .venv 已安装、.env 指向 127.0.0.1 端口）:
    .venv/bin/python tools/doc_checkpoint.py export <out.tar.gz>
    .venv/bin/python tools/doc_checkpoint.py import <checkpoint.tar.gz>
"""

from __future__ import annotations

import argparse
import json
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

from common import client
from common.client.milvus_client import MilvusChunksField, MilvusDocsField
from common.config.env_config import ENV_CONFIG
from common.utils.checkpoint import (
    MANIFEST_NAME,
    build_manifest,
    parse_manifest,
    remap_chunks_doc_id,
    row_from_jsonable,
    row_to_jsonable,
    validate_manifest,
)

DOCS_SPARSE_FIELDS = (MilvusDocsField.KEYWORDS_SPARSE_VECTOR,)
CHUNKS_SPARSE_FIELDS = (MilvusChunksField.CONTENT_SPARSE_VECTOR,)

DOCS_FILE = "milvus/docs.jsonl"
CHUNKS_FILE = "milvus/chunks.jsonl"
MINIO_DIR = "minio"


# --------------------------------------------------------------------------- #
# 导出
# --------------------------------------------------------------------------- #
def _write_jsonl(path: Path, rows: list[dict], sparse_fields: tuple[str, ...]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(
                json.dumps(row_to_jsonable(row, sparse_fields), ensure_ascii=False)
                + "\n"
            )
    return len(rows)


def _tar_root_name(tar_path: Path) -> str:
    name = tar_path.name
    if name.endswith(".tar.gz"):
        name = name[: -len(".tar.gz")]
    return name or "doc-checkpoint"


def _make_tar(src_dir: Path, tar_path: Path) -> None:
    arc_root = _tar_root_name(tar_path)
    with tarfile.open(tar_path, "w:gz") as tar:
        for path in sorted(src_dir.rglob("*")):
            if path.is_file():
                tar.add(path, arcname=f"{arc_root}/{path.relative_to(src_dir)}")


def _safe_milvus_version(milvus) -> str:
    try:
        return str(milvus.get_server_version())
    except Exception:
        return ""


def export_checkpoint(tar_path: Path) -> dict[str, Any]:
    """导出当前文档状态到 tar.gz，返回 manifest（供日志/断言）。"""
    milvus = client.get_milvus_client()
    minio = client.get_minio_client()

    docs = milvus.query_docs_all()
    chunks = milvus.query_chunks_all()
    print(f"Milvus 导出: docs={len(docs)}, chunks={len(chunks)}")

    with tempfile.TemporaryDirectory(prefix="doc-checkpoint-") as tmp:
        root = Path(tmp)

        docs_count = _write_jsonl(root / DOCS_FILE, docs, DOCS_SPARSE_FIELDS)
        chunks_count = _write_jsonl(root / CHUNKS_FILE, chunks, CHUNKS_SPARSE_FIELDS)

        minio_dir = root / MINIO_DIR
        object_count = 0
        total_bytes = 0
        for object_name in minio.list_object_names():
            dest = minio_dir / object_name
            dest.parent.mkdir(parents=True, exist_ok=True)
            minio.download_object(object_name, str(dest))
            object_count += 1
            total_bytes += dest.stat().st_size
        print(f"MinIO 导出: {object_count} 个对象, {total_bytes} 字节")

        manifest = build_manifest(
            docs_count=docs_count,
            chunks_count=chunks_count,
            minio_object_count=object_count,
            minio_total_bytes=total_bytes,
            embedding_dense_dimension=ENV_CONFIG.dashscope.embedding_dense_dimension,
            collection_docs=ENV_CONFIG.milvus.collection_docs,
            collection_chunks=ENV_CONFIG.milvus.collection_chunks,
            bucket_name=ENV_CONFIG.minio.bucket_name,
            milvus_version=_safe_milvus_version(milvus),
        )
        (root / MANIFEST_NAME).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        tar_path.parent.mkdir(parents=True, exist_ok=True)
        _make_tar(root, tar_path)

    print(f"checkpoint 已导出: {tar_path}")
    return manifest


# --------------------------------------------------------------------------- #
# 导入
# --------------------------------------------------------------------------- #
def _read_jsonl(path: Path, sparse_fields: tuple[str, ...]) -> list[dict]:
    rows: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rows.append(row_from_jsonable(json.loads(line), sparse_fields))
    return rows


def _find_manifest(root: Path) -> Path:
    candidates = sorted(root.rglob(MANIFEST_NAME))
    if not candidates:
        raise ValueError(f"checkpoint 包内缺少 {MANIFEST_NAME}")
    if len(candidates) > 1:
        raise ValueError(
            f"checkpoint 包内含多个 {MANIFEST_NAME}: {[str(c) for c in candidates]}"
        )
    return candidates[0]


def _list_minio_files(base: Path) -> list[Path]:
    minio_dir = base / MINIO_DIR
    if not minio_dir.is_dir():
        raise ValueError(f"checkpoint 包内缺少 {MINIO_DIR}/ 目录")
    return sorted(p for p in minio_dir.rglob("*") if p.is_file())


def _clear_doc_state(milvus, minio) -> None:
    """清空当前文档状态：drop Milvus 两集合 + 删 MinIO `minirag` bucket（不动 Mongo）。"""
    for collection_name in (
        ENV_CONFIG.milvus.collection_docs,
        ENV_CONFIG.milvus.collection_chunks,
    ):
        if milvus.has_collection(collection_name):
            milvus.drop_collection(collection_name)
            print(f"已删除 Milvus 集合: {collection_name}")
    minio.remove_bucket()
    print(f"已删除 MinIO bucket: {ENV_CONFIG.minio.bucket_name}")


def _insert_docs(milvus, docs: list[dict]) -> dict[int, int]:
    """重插 docs（auto_id 重新生成），返回 旧 id -> 新 id 映射。"""
    if not docs:
        return {}
    rows = []
    for row in docs:
        copy = dict(row)
        copy.pop("id", None)  # auto_id 集合不允许显式传主键
        rows.append(copy)

    ret = milvus.insert(
        collection_name=ENV_CONFIG.milvus.collection_docs,
        data=rows,
    )
    new_ids = ret.get("ids") or []
    if len(new_ids) != len(docs):
        raise RuntimeError(
            f"docs 重插条数不一致: 期望 {len(docs)}, 实际 ids={len(new_ids)}"
        )

    id_map: dict[int, int] = {}
    for old_row, new_id in zip(docs, new_ids):
        id_map[int(old_row["id"])] = int(new_id)
    return id_map


def _insert_chunks(milvus, chunks: list[dict], id_map: dict[int, int]) -> int:
    if not chunks:
        return 0
    rows = []
    for row in remap_chunks_doc_id(chunks, id_map):
        copy = dict(row)
        copy.pop("id", None)
        rows.append(copy)

    ret = milvus.insert(
        collection_name=ENV_CONFIG.milvus.collection_chunks,
        data=rows,
    )
    count = ret.get("insert_count", 0)
    if count != len(chunks):
        raise RuntimeError(f"chunks 重插条数不一致: 期望 {len(chunks)}, 实际 {count}")
    return count


def _restore_minio(minio, minio_dir: Path, files: list[Path]) -> int:
    """按相对路径还原 MinIO 对象（object_name 原样，库里 URL 零改写）。"""
    count = 0
    for path in files:
        object_name = path.relative_to(minio_dir).as_posix()
        minio.upload_object(object_name, str(path))
        count += 1
    return count


def import_checkpoint(tar_path: Path) -> dict[str, Any]:
    """从 tar.gz 还原文档状态，返回 manifest。失败时优先于任何写库操作抛错。"""
    milvus = client.get_milvus_client()
    minio = client.get_minio_client()

    with tempfile.TemporaryDirectory(prefix="doc-restore-") as tmp:
        root = Path(tmp)
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(root, filter="data")

        manifest_path = _find_manifest(root)
        manifest = parse_manifest(manifest_path.read_text(encoding="utf-8"))
        validate_manifest(
            manifest,
            embedding_dense_dimension=ENV_CONFIG.dashscope.embedding_dense_dimension,
        )
        base = manifest_path.parent

        docs = _read_jsonl(base / DOCS_FILE, DOCS_SPARSE_FIELDS)
        chunks = _read_jsonl(base / CHUNKS_FILE, CHUNKS_SPARSE_FIELDS)
        minio_files = _list_minio_files(base)

        if len(docs) != manifest.get("docs_count"):
            raise ValueError(
                f"checkpoint 数据不完整: docs 期望 {manifest.get('docs_count')}, "
                f"实际 {len(docs)}"
            )
        if len(chunks) != manifest.get("chunks_count"):
            raise ValueError(
                f"checkpoint 数据不完整: chunks 期望 {manifest.get('chunks_count')}, "
                f"实际 {len(chunks)}"
            )
        if len(minio_files) != manifest.get("minio_object_count"):
            raise ValueError(
                f"checkpoint 数据不完整: MinIO 对象期望 "
                f"{manifest.get('minio_object_count')}, 实际 {len(minio_files)}"
            )

        _clear_doc_state(milvus, minio)

        milvus.prepare_docs_collection()
        milvus.prepare_chunks_collection()
        minio.prepare_bucket()
        print("集合与 bucket 已重建")

        id_map = _insert_docs(milvus, docs)
        print(f"docs 已重插: {len(docs)} 行")

        chunk_count = _insert_chunks(milvus, chunks, id_map)
        print(f"chunks 已重插: {chunk_count} 行")

        restored = _restore_minio(minio, base / MINIO_DIR, minio_files)
        print(f"MinIO 已还原: {restored} 个对象")

    print(f"文档状态已从 {tar_path} 还原；MongoDB 未改动。")
    return manifest


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="doc_checkpoint",
        description="文档状态 checkpoint 导出 / 导入（Milvus 两集合 + MinIO minirag bucket）",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    export = subparsers.add_parser("export", help="导出当前文档状态为 tar.gz")
    export.add_argument("output", help="输出 tar.gz 路径")

    restore = subparsers.add_parser("import", help="从 tar.gz 还原文档状态")
    restore.add_argument("checkpoint", help="checkpoint tar.gz 路径")
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "export":
            export_checkpoint(Path(args.output))
        else:
            import_checkpoint(Path(args.checkpoint))
    except Exception as exc:  # noqa: BLE001 - CLI 顶层兜底，转成可读错误与退出码
        print(f"[错误] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
