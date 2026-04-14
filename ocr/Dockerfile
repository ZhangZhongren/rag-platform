# Paddle 官方 wheel 以 Linux x86_64 / aarch64 为主；本地 Mac 可直接在本目录用 Python 3.11 venv 安装运行。
# 构建时若无法访问 docker.io，可在项目根 .env 设置 OCR_PYTHON_BASE_IMAGE 为镜像站地址（见 docker-compose.yml 注释）。
ARG PYTHON_BASE_IMAGE=python:3.11-slim-bookworm
FROM ${PYTHON_BASE_IMAGE}

# opencv-python-headless 仍会加载需 libGL 的模块；slim 镜像需补系统库
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    libglib2.0-0 \
    libgl1 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

ENV PYTHONUNBUFFERED=1
ENV PADDLE_OCR_LANG=ch

EXPOSE 8890

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8890"]
