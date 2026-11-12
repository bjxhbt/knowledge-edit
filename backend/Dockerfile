# ---- Stage 1: Build ----
FROM python:3.11-slim AS builder

WORKDIR /build
COPY pyproject.toml .

# 构建器用 uv 装依赖：公司出口按连接限速（实测单连接 ~200kB/s），串行 pip 拉不满带宽，
# uv 并行下载显著提速；缓存挂载使改依赖时只下载新增包。uv 默认不编译字节码（等价
# 原 --no-compile）；--prefix 布局与 pip 一致——脚本 shebang 指向真实解释器，
# 拷入 /usr/local 后照常可用（已用 0.12.17 实测验证，升级 uv 需复核）。
# 单一阿里云源：pypi.org 境外，在公司网里最先劣化。UV_HTTP_TIMEOUT 放宽慢链路超时。
ENV UV_HTTP_TIMEOUT=120
RUN pip install --no-cache-dir --index-url https://mirrors.aliyun.com/pypi/simple/ uv==0.12.17
# OFD 依赖组可参数化：内部/企业版默认装 .[ofd]（PyMuPDF 等）；社区版构建传
# OFD_EXTRA 为空（docker build --build-arg OFD_EXTRA= 或 compose build.args），不引入 AGPL 依赖
ARG OFD_EXTRA=.[ofd]
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --prefix=/install --index-url https://mirrors.aliyun.com/pypi/simple/ ".${OFD_EXTRA}"

# ---- Stage 2: Runtime ----
FROM python:3.11-slim

WORKDIR /app

# Install runtime deps (for Pillow / lxml etc.) + Chromium 依赖（打印导出 PDF/OFD：
# playwright 无头 Chromium 渲染打印 HTML，需一组字体与共享库）
# 字体取舍：公文字体由前端打印 HTML 以 @font-face 内嵌（printUtils.ts），容器字体只兜底
# 缺字/回退场景。fonts-noto-cjk 的 TTC 含黑/宋/明全字重共 90MB，兜底用文泉驿正黑（17MB，
# 含基本汉字集）足够；实测删除后 PDF 导出中文正常，需要更全的字形覆盖时再装回 noto。
RUN apt-get update && \
    apt-get install -y --no-install-recommends libxml2 libxslt1.1 libjpeg62-turbo \
      fonts-wqy-zenhei \
      libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
      libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
      libgbm1 libpango-1.0-0 libcairo2 libasound2 libatspi2.0-0 && \
    rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Remove unnecessary files from installed packages
RUN find /usr/local/lib -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; \
    find /usr/local/lib -type d -name tests -exec rm -rf {} + 2>/dev/null; \
    find /usr/local/lib -type f -name "*.pyi" -delete 2>/dev/null; \
    rm -rf /usr/local/lib/python3.11/site-packages/pip* \
           /usr/local/lib/python3.11/site-packages/setuptools*

# 打印导出（PDF/OFD）：安装无头 Chromium（渲染打印 HTML）。apt 运行库已在上面装齐，
# 无需 --with-deps；必须排在 COPY . . 之前——放后面会跟应用代码同层失效，
# 每次改代码都重新下载 Chromium（构建时间翻倍的根源）。
# --only-shell：只装 chrome-headless-shell（261MB）。p.chromium.launch() 无参只跑无头，
# 实测进程就是 chrome-headless-shell；不带此参数会额外下载完整 chromium（393MB）白占体积。
# 若将来需要 headless=False（有头渲染/复杂截图），再换回 `install chromium`。
RUN playwright install --only-shell chromium

# Copy application code
COPY . .

# Create upload directory
RUN mkdir -p /data/uploads/images

EXPOSE 48078

CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-48078} --workers 4
