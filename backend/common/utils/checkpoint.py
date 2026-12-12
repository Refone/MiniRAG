"""文档 checkpoint 的纯数据变换（tier 0：只依赖标准库）。

导出 / 导入的 I/O 编排在 `tools/doc_checkpoint.py`，本模块只放可单测的纯函数：
稀疏向量 JSON 序列化、Milvus 行字段变换、chunks.doc_id 重映射、manifest 构建与校验。

为什么单独成模块：`tools/` 不在 pytest 的 pythonpath 里，纯函数放进
`common/utils` 才能被默认单测套件直接覆盖，也符合「先写测试再实现」的约定。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

# checkpoint 文件格式版本：manifest 结构变化时递增，旧包不可导入。
SCHEMA_VERSION = 1
MANIFEST_NAME = "manifest.json"

# 稀疏向量在 JSON 中的键（dict[int, float] 的 int 键不能直接进 JSON）
_SPARSE_INDICES = "indices"
_SPARSE_VALUES = "values"


def sparse_to_json(sparse: dict[int, float]) -> dict[str, Any]:
    """Milvus 稀疏向量 dict[int,float] -> JSON 可序列化结构。

    索引排序保证输出确定，便于 diff / 校验。
    """
    indices = sorted(sparse.keys())
    return {_SPARSE_INDICES: indices, _SPARSE_VALUES: [sparse[i] for i in indices]}


def sparse_from_json(data: dict[str, Any]) -> dict[int, float]:
    """`sparse_to_json` 的逆变换；结构非法时抛 ValueError。"""
    indices = data.get(_SPARSE_INDICES)
    values = data.get(_SPARSE_VALUES)
    if not isinstance(indices, list) or not isinstance(values, list):
        raise ValueError(f"稀疏向量结构非法 (indices/values 非数组): {data!r}")
    if len(indices) != len(values):
        raise ValueError(
            f"稀疏向量 indices/values 长度不一致: {len(indices)} vs {len(values)}"
        )
    return {int(i): float(v) for i, v in zip(indices, values)}


def row_to_jsonable(
    row: dict[str, Any], sparse_fields: tuple[str, ...]
) -> dict[str, Any]:
    """把一行 Milvus 行中稀疏向量字段替换为 JSON 结构，其余字段原样保留。"""
    return {
        key: sparse_to_json(value) if key in sparse_fields else value
        for key, value in row.items()
    }


def row_from_jsonable(
    row: dict[str, Any], sparse_fields: tuple[str, ...]
) -> dict[str, Any]:
    """`row_to_jsonable` 的逆变换：把稀疏向量字段还原为 dict[int, float]。"""
    return {
        key: sparse_from_json(value) if key in sparse_fields else value
        for key, value in row.items()
    }


def remap_chunks_doc_id(
    chunks: list[dict[str, Any]], id_map: dict[int, int]
) -> list[dict[str, Any]]:
    """按 旧 doc_id -> 新 doc_id 重映射 chunks，缺失映射抛 KeyError（数据不完整）。

    还原时 docs 用 auto_id 重插会拿到新的主键，chunks.doc_id 必须跟着改，
    否则切片与文档脱钩。
    """
    remapped: list[dict[str, Any]] = []
    for chunk in chunks:
        copy = dict(chunk)
        old_doc_id = int(copy["doc_id"])
        copy["doc_id"] = id_map[old_doc_id]
        remapped.append(copy)
    return remapped


def build_manifest(
    *,
    docs_count: int,
    chunks_count: int,
    minio_object_count: int,
    minio_total_bytes: int,
    embedding_dense_dimension: int,
    collection_docs: str,
    collection_chunks: str,
    bucket_name: str,
    milvus_version: str,
) -> dict[str, Any]:
    """构造 manifest（写入 checkpoint 包根目录，还原前做兼容性校验）。"""
    return {
        "schema_version": SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "docs_count": docs_count,
        "chunks_count": chunks_count,
        "minio_object_count": minio_object_count,
        "minio_total_bytes": minio_total_bytes,
        "embedding_dense_dimension": embedding_dense_dimension,
        "collection_docs": collection_docs,
        "collection_chunks": collection_chunks,
        "bucket_name": bucket_name,
        "milvus_version": milvus_version,
    }


def parse_manifest(raw: str) -> dict[str, Any]:
    """解析 manifest JSON；非法 JSON 抛 ValueError。"""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"manifest 顶层应为对象，实际 {type(data).__name__}")
    return data


def validate_manifest(
    manifest: dict[str, Any], *, embedding_dense_dimension: int
) -> None:
    """还原前校验兼容性；不兼容抛 ValueError（避免污染当前文档状态）。

    硬性约束：格式版本与向量维度必须一致。集合/桶名仅作溯源记录，
    还原始终写入当前 `.env` 指向的名字，因此不参与校验。
    """
    version = manifest.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ValueError(
            f"checkpoint 格式版本不兼容: 期望 {SCHEMA_VERSION}, 实际 {version!r}"
        )

    dim = manifest.get("embedding_dense_dimension")
    if dim != embedding_dense_dimension:
        raise ValueError(
            "checkpoint 向量维度与当前配置不一致: "
            f"期望 {embedding_dense_dimension}, 实际 {dim!r}"
        )
