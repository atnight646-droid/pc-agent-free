# Fallback deploy path: Render -> New -> Web Service -> Runtime: Docker.
# Nothing to guess: the Python version, the packages and the start command are
# all fixed here, so the build cannot fail on a missing Python version.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

COPY web/requirements.txt ./web/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r web/requirements.txt

COPY web ./web

EXPOSE 8000

CMD ["sh", "-c", "gunicorn --chdir web app:app --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 60 --access-logfile -"]
