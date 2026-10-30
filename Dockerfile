# 合同合规审查系统 —— 容器镜像
#
# 只装 requirements.txt 里的运行时依赖；OCR 那套（paddleocr/paddlepaddle）
# 单独在 requirements-ocr.txt 里，默认不装：它要 756MB 模型权重，且只在
# CONTRACT_REVIEW_OCR_ENABLED=1 时才需要。
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libgomp1 是 numpy / scikit-learn / onnxruntime 的 OpenMP 运行时；
# curl 给 HEALTHCHECK 用。装完清 apt 缓存，不留编译工具链。
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
# 国内网络直连 pypi.org 经常超时（实测 ReadTimeoutError: files.pythonhosted.org）。
# 慢的话换镜像源：docker build --build-arg PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple .
ARG PIP_INDEX_URL=https://pypi.org/simple
RUN pip install --index-url "$PIP_INDEX_URL" --retries 5 --timeout 120 -r requirements.txt

COPY . .

# 运行期目录（临时文件、缓存、上传、报告）都在项目内，容器里也一样。
RUN mkdir -p .runtime/tmp .runtime/gradio .runtime/cache data/reviews

EXPOSE 17860

# 索引准备中会返回 503 preparing，所以只看 HTTP 通不通，不看 status 字段。
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=5 \
    CMD curl -fsS -o /dev/null "http://127.0.0.1:${CONTRACT_REVIEW_PORT:-17860}/api/health" || exit 1

# 先跑建库建表（幂等），再起服务；服务自己不做迁移。
CMD ["python", "-B", "scripts/container_entrypoint.py"]
