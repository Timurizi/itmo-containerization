FROM python:3.13.13-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_CACHE=1 \
    PATH="/app/.venv/bin:$PATH" \
    FINANCE_DASHBOARD_CONFIG=/data/.finance_dashboard.json \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.11.25 \
    && uv sync --locked --no-dev --no-install-project

COPY app.py ./
COPY finance_dashboard ./finance_dashboard
RUN groupadd --gid 10001 dashboard \
    && useradd --uid 10001 --gid 10001 --create-home dashboard \
    && install -d -o 10001 -g 10001 /data \
    && touch /data/.keep \
    && chown 10001:10001 /data/.keep

USER 10001:10001
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
