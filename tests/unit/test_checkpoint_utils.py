"""common/utils/checkpoint.py 的纯函数单测（无网络 / 无 key）。"""

import json

import pytest

from common.utils.checkpoint import (
    SCHEMA_VERSION,
    build_manifest,
    parse_manifest,
    remap_chunks_doc_id,
    row_from_jsonable,
    row_to_jsonable,
    sparse_from_json,
    sparse_to_json,
    validate_manifest,
)


def test_sparse__roundtrip__preserves_int_float_map() -> None:
    """Given 稀疏向量 dict[int,float]；When 序列化再反序列化；Then 原样还原。"""
    sparse = {11: 0.6875, 3: 0.25, 0: 1.0}
    assert sparse_from_json(sparse_to_json(sparse)) == sparse, "期望稀疏向量无损往返"


def test_sparse__sorted_indices__deterministic_json() -> None:
    """Given 无序稀疏向量；When 序列化；Then indices 升序，输出确定。"""
    sparse = {20: 0.5, 2: 0.1, 10: 0.3}
    data = sparse_to_json(sparse)
    assert data["indices"] == [2, 10, 20], "期望 indices 升序"
    assert data["values"] == [0.1, 0.3, 0.5], "期望 values 与升序 indices 对齐"


def test_sparse_from_json__length_mismatch__raises() -> None:
    """Given indices/values 长度不一致；When 反序列化；Then 抛 ValueError。"""
    with pytest.raises(ValueError, match="长度不一致"):
        sparse_from_json({"indices": [1, 2], "values": [0.5]})


def test_sparse_from_json__non_list__raises() -> None:
    """Given 非数组结构；When 反序列化；Then 抛 ValueError。"""
    with pytest.raises(ValueError, match="结构非法"):
        sparse_from_json({"indices": 1, "values": [0.5]})


def test_row__roundtrip__only_sparse_field_transformed() -> None:
    """Given 含稀疏与标量字段的一行；When json 往返；Then 稀疏转 JSON、标量原样。"""
    row = {
        "id": 7,
        "title": "文档",
        "sparse_vec": {1: 0.5, 2: 0.25},
        "dense_vec": [0.1, 0.2],
    }
    jsonable = row_to_jsonable(row, ("sparse_vec",))
    assert isinstance(jsonable["sparse_vec"], dict), "期望稀疏字段被替换为 JSON 结构"
    assert jsonable["sparse_vec"]["indices"] == [1, 2]
    assert jsonable["dense_vec"] == [0.1, 0.2], "期望非稀疏字段原样保留"

    restored = row_from_jsonable(jsonable, ("sparse_vec",))
    assert restored == row, "期望行字段无损往返"


def test_remap_chunks_doc_id__remaps_and_preserves_other_fields() -> None:
    """Given 旧->新 doc_id 映射；When 重映射 chunks；Then doc_id 更新、其余字段保留。"""
    chunks = [
        {"id": 100, "doc_id": 5, "chunk_content": "a"},
        {"id": 101, "doc_id": 5, "chunk_content": "b"},
        {"id": 102, "doc_id": 9, "chunk_content": "c"},
    ]
    remapped = remap_chunks_doc_id(chunks, {5: 500, 9: 900})
    assert [c["doc_id"] for c in remapped] == [500, 500, 900], "期望 doc_id 全部重映射"
    assert [c["chunk_content"] for c in remapped] == ["a", "b", "c"], "期望其余字段保留"
    assert [c["id"] for c in remapped] == [100, 101, 102], "期望主键 id 不被动到"


def test_remap_chunks_doc_id__missing_mapping__raises_keyerror() -> None:
    """Given 映射缺失某 doc_id；When 重映射；Then 抛 KeyError。"""
    with pytest.raises(KeyError):
        remap_chunks_doc_id([{"doc_id": 42}], {})


def test_manifest__build_and_parse__roundtrip() -> None:
    """Given 构造参数；When build 后 parse；Then 字段一致且含 schema_version。"""
    manifest = build_manifest(
        docs_count=3,
        chunks_count=98,
        minio_object_count=49,
        minio_total_bytes=12345,
        embedding_dense_dimension=1024,
        collection_docs="minirag_docs",
        collection_chunks="minirag_chunks",
        bucket_name="minirag",
        milvus_version="v3.0.2",
    )
    parsed = parse_manifest(json.dumps(manifest))
    assert parsed["schema_version"] == SCHEMA_VERSION
    assert parsed["docs_count"] == 3
    assert parsed["embedding_dense_dimension"] == 1024


def test_parse_manifest__invalid_json__raises() -> None:
    """Given 非法 JSON；When parse；Then 抛 ValueError。"""
    with pytest.raises(ValueError):
        parse_manifest("{not json")


def test_parse_manifest__non_dict__raises() -> None:
    """Given 顶层非对象；When parse；Then 抛 ValueError。"""
    with pytest.raises(ValueError, match="对象"):
        parse_manifest("[1, 2, 3]")


def test_validate_manifest__matching_version_dim__passes() -> None:
    """Given 版本与维度一致；When 校验；Then 不抛错。"""
    validate_manifest(
        {"schema_version": SCHEMA_VERSION, "embedding_dense_dimension": 1024},
        embedding_dense_dimension=1024,
    )


def test_validate_manifest__version_mismatch__raises() -> None:
    """Given 版本不一致；When 校验；Then 抛 ValueError。"""
    with pytest.raises(ValueError, match="版本不兼容"):
        validate_manifest(
            {"schema_version": SCHEMA_VERSION + 1, "embedding_dense_dimension": 1024},
            embedding_dense_dimension=1024,
        )


def test_validate_manifest__dim_mismatch__raises() -> None:
    """Given 向量维度不一致；When 校验；Then 抛 ValueError。"""
    with pytest.raises(ValueError, match="维度"):
        validate_manifest(
            {"schema_version": SCHEMA_VERSION, "embedding_dense_dimension": 512},
            embedding_dense_dimension=1024,
        )
