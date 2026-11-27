FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY bot ./bot
COPY mock_api ./mock_api
COPY e2e ./e2e
COPY config ./config

# run as an unprivileged user
RUN useradd --create-home --uid 10001 app && mkdir -p /app/e2e/out && chown app /app/e2e/out
USER app

CMD ["python", "-m", "bot"]
