FROM python:3.13-slim
WORKDIR /app
COPY requirements.lock.txt .
RUN pip install --no-cache-dir -r requirements.lock.txt
COPY pyproject.toml ./
COPY astraguard ./astraguard
COPY scripts ./scripts
COPY eps_guard_v/src ./eps_guard_v/src
COPY eps_guard_v/config ./eps_guard_v/config
COPY eps_guard_v/raw ./eps_guard_v/raw
COPY eps_guard_v/data/processed ./eps_guard_v/data/processed
COPY knowledge ./knowledge
COPY models ./models
COPY reports ./reports
COPY benchmarks ./benchmarks
COPY evaluation ./evaluation
COPY web ./web
RUN pip install --no-deps --no-build-isolation -e . && useradd --create-home appuser && mkdir -p /app/data/runtime && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["uvicorn", "astraguard.api:app", "--host", "0.0.0.0", "--port", "8000"]
