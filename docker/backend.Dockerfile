# 依赖源由仓库根 .env 统一配置（经 compose build args 注入）:
#   PYPI_INDEX_URL=...  PYTHON_IMAGE=...  UV_IMAGE=...
# 直接执行 docker compose build 时，默认值使用官方源。
ARG PYTHON_IMAGE=python:3.12-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:latest

# 单独一层用于拷贝 uv 静态二进制 (COPY --from 不支持变量展开)
FROM ${UV_IMAGE} AS uv

FROM ${PYTHON_IMAGE}

COPY --from=uv /uv /uvx /bin/

ENV PYTHONPATH=/app/backend \
    PROJECT_ROOT=/app \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# 依赖层 (可缓存): 只复制依赖清单, 避免源码改动触发重装 torch 等重依赖
COPY pyproject.toml uv.lock ./

# uv.lock 记录的是 pypi.org / files.pythonhosted.org 地址, 仅设置索引不会改变
# 已锁定 wheel 的下载地址; 因此非官方索引时先按该索引重新锁定（版本不变,
# 只重写 source/URL），再用 --frozen 安装。
ARG PYPI_INDEX_URL=https://pypi.org/simple
RUN set -eu; \
    if [ "$PYPI_INDEX_URL" = "https://pypi.org/simple" ]; then \
        uv sync --frozen --no-dev --no-install-project; \
    else \
        echo "==> PyPI index: $PYPI_INDEX_URL"; \
        uv lock --default-index "$PYPI_INDEX_URL"; \
        uv sync --frozen --no-dev --no-install-project; \
    fi

# 源码层
COPY backend ./backend

EXPOSE 8000

# 直接用 venv 内的 uvicorn, 避免 uv run 重新探测/构建项目
CMD [".venv/bin/uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
