# Конфигурация подготовлена с помощью Codex.
FROM python:3.13-slim

WORKDIR /app
COPY src/clean.py src/clean.py

CMD ["python", "src/clean.py"]
