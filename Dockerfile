FROM python:3.13-slim
WORKDIR /app
COPY requirements.lock.txt .
RUN pip install --no-cache-dir -r requirements.lock.txt
COPY astraguard ./astraguard
COPY knowledge ./knowledge
COPY models ./models
COPY reports ./reports
COPY web ./web
RUN useradd --create-home appuser && mkdir -p /app/data/runtime && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["uvicorn", "astraguard.api:app", "--host", "0.0.0.0", "--port", "8000"]
