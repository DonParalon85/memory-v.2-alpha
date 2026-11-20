FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY api/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY api /app
COPY mcp /app/mcp
COPY web /app/web
COPY extension /app/extension
RUN pip install --no-cache-dir -r /app/mcp/requirements.txt

COPY migrations/schema.sql /app/schema.sql
RUN chmod +x /app/entrypoint.sh

ENV MEMORY_DB=/data/memory_v2.db
ENV MEMORY_SCHEMA=/app/schema.sql
ENV MEMORY_HOST=0.0.0.0
ENV MEMORY_PORT=8002

EXPOSE 8002

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/health', timeout=3)"

ENTRYPOINT ["/app/entrypoint.sh"]
