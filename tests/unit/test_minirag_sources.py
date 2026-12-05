"""minirag.py 依赖源解析与测速的单测（不访问网络 / 不调用 Docker）。"""

import importlib.util
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]


def load_minirag():
    """按文件路径加载仓库根的 minirag.py。"""
    spec = importlib.util.spec_from_file_location(
        "minirag_sources", ROOT / "minirag.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class Args:
    def __init__(self, mirror="cn", pypi_index=None, npm_registry=None):
        self.mirror = mirror
        self.pypi_index = pypi_index
        self.npm_registry = npm_registry


def write_env(tmp_path, text):
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    return path


def test_sources__cn_mode__env_overrides_and_cn_fallback(tmp_path, monkeypatch):
    """Given .env 只配置部分源 When 按 cn 解析 Then 已配置用 .env, 其余回落国内默认。"""
    minirag = load_minirag()
    env = write_env(
        tmp_path,
        "PYPI_INDEX_URL=https://mirror.example/simple\nUV_IMAGE=mirror.example/uv:1\n",
    )
    monkeypatch.setattr(minirag, "ENV_FILE", env)

    config = minirag.resolve_sources(Args(mirror="cn"))

    assert config.values["PYPI_INDEX_URL"] == "https://mirror.example/simple"
    assert config.values["UV_IMAGE"] == "mirror.example/uv:1"
    assert config.values["NPM_REGISTRY"] == minirag.CN_NPM_REGISTRY
    assert config.mode == "cn"


def test_sources__global_mode__ignores_env_mirrors(tmp_path, monkeypatch):
    """Given .env 配了国内源 When 按 global 解析 Then 全部使用官方默认值。"""
    minirag = load_minirag()
    env = write_env(
        tmp_path,
        "PYPI_INDEX_URL=https://mirror.example/simple\n"
        "UV_IMAGE=mirror.example/uv:1\n"
        "ETCD_IMAGE=mirror.example/etcd:1\n",
    )
    monkeypatch.setattr(minirag, "ENV_FILE", env)

    config = minirag.resolve_sources(Args(mirror="global"))

    assert config.values["PYPI_INDEX_URL"] == minirag.DEFAULT_PYPI_INDEX
    assert config.values["UV_IMAGE"] == "ghcr.io/astral-sh/uv:latest"
    assert config.values["ETCD_IMAGE"] == "quay.io/coreos/etcd:v3.5.25"
    assert config.mode == "global"


def test_sources__cli_override__wins_over_env(tmp_path, monkeypatch):
    """Given .env 配了源 When 命令行再指定 Then 命令行优先。"""
    minirag = load_minirag()
    env = write_env(tmp_path, "PYPI_INDEX_URL=https://mirror.example/simple\n")
    monkeypatch.setattr(minirag, "ENV_FILE", env)

    config = minirag.resolve_sources(
        Args(
            mirror="cn",
            pypi_index="https://cli.example/simple",
            npm_registry="https://cli.example/npm",
        )
    )

    assert config.values["PYPI_INDEX_URL"] == "https://cli.example/simple"
    assert config.values["NPM_REGISTRY"] == "https://cli.example/npm"


def test_sources__legacy_uv_index_url__used_as_pypi(tmp_path, monkeypatch):
    """Given .env 只有旧变量 UV_INDEX_URL When 按 cn 解析 Then 仍作为 PyPI 索引。"""
    minirag = load_minirag()
    env = write_env(tmp_path, "UV_INDEX_URL=https://legacy.example/simple\n")
    monkeypatch.setattr(minirag, "ENV_FILE", env)

    config = minirag.resolve_sources(Args(mirror="cn"))

    assert config.values["PYPI_INDEX_URL"] == "https://legacy.example/simple"


def test_sources__invalid_min_speed__falls_back_to_default(tmp_path, monkeypatch):
    """Given SOURCE_MIN_SPEED_KBPS 非整数 When 解析 Then 使用默认阈值。"""
    minirag = load_minirag()
    env = write_env(tmp_path, "SOURCE_MIN_SPEED_KBPS=fast\n")
    monkeypatch.setattr(minirag, "ENV_FILE", env)

    config = minirag.resolve_sources(Args(mirror="cn"))

    assert config.min_speed_kbps == minirag.DEFAULT_MIN_SPEED_KBPS


def test_probe_http_source__slow_sample__not_qualified(monkeypatch):
    """Given 512KB 样本耗时过长 When 探测 npm 源 Then 判为不合格。"""
    minirag = load_minirag()
    spec = next(item for item in minirag.SOURCE_SPECS if item.key == "NPM_REGISTRY")
    monkeypatch.setattr(
        minirag,
        "_download_sample",
        lambda url, **kwargs: (True, 128 * 1024, 4.0, "HTTP 200"),
    )

    result = minirag._probe_http_source(spec, "https://registry.example", 256)

    assert result.ok is False
    assert "32 KB/s" in result.detail


def test_probe_http_source__fast_sample__qualified(monkeypatch):
    """Given 512KB 样本下载很快 When 探测 npm 源 Then 判为合格。"""
    minirag = load_minirag()
    spec = next(item for item in minirag.SOURCE_SPECS if item.key == "NPM_REGISTRY")
    monkeypatch.setattr(
        minirag,
        "_download_sample",
        lambda url, **kwargs: (True, 512 * 1024, 0.5, "HTTP 200"),
    )

    result = minirag._probe_http_source(spec, "https://registry.example", 256)

    assert result.ok is True


def test_probe_image_source__cached_image__skips_pull(monkeypatch):
    """Given 镜像已在本地 When 探测镜像源 Then 跳过 docker pull。"""
    minirag = load_minirag()
    spec = next(item for item in minirag.SOURCE_SPECS if item.key == "UV_IMAGE")
    monkeypatch.setattr(minirag, "image_exists", lambda image: True)
    calls = []
    monkeypatch.setattr(
        minirag, "run_stream", lambda *args, **kwargs: calls.append(args)
    )

    result = minirag._probe_image_source(spec, "example/uv:1", 256, True)

    assert result.ok is True
    assert "已缓存" in result.detail
    assert calls == []


def test_probe_image_source__docker_unavailable__skipped(monkeypatch):
    """Given Docker 不可用 When 探测镜像源 Then 标记跳过而不是失败。"""
    minirag = load_minirag()
    spec = next(item for item in minirag.SOURCE_SPECS if item.key == "UV_IMAGE")

    result = minirag._probe_image_source(spec, "example/uv:1", 256, False)

    assert result.ok is True
    assert result.skipped is True
