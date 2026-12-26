# syntax=docker/dockerfile:1

# ---------- 阶段一：构建前端 ----------
FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.ts tsconfig.json ./
COPY public ./public
COPY src ./src
RUN npm run build

# ---------- 阶段二：运行时 ----------
FROM python:3.12-slim-bookworm AS runtime

# LibreOffice 用于把 PPT/PPTX/DOC/DOCX 转成 PDF 预览并定位页码；
# Noto CJK 保证转换后的中文不缺字。装进镜像后使用者无需再装任何东西。
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libreoffice-impress \
      libreoffice-writer \
      fonts-noto-cjk \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY run.py ./
COPY server ./server
COPY samples ./samples
COPY --from=frontend /build/dist ./dist

# 数据（SQLite、资料副本、预览）放在 /data，compose 会挂命名卷持久化。
# 容器内监听 0.0.0.0，compose 只把端口发布到宿主机 127.0.0.1，
# 因此默认仍然只有本机能访问。
ENV COURSE_HOST=0.0.0.0 \
    COURSE_PORT=8765 \
    COURSE_DATA=/data \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 course \
 && mkdir -p /data \
 && chown -R course:course /app /data
USER course
VOLUME ["/data"]
EXPOSE 8765

HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=4 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/courses', timeout=4)" || exit 1

CMD ["python", "run.py"]
