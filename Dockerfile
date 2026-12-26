FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 pathway

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY data ./data

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir "pathway[xpack-llm]==0.35.0" . \
    && mkdir -p /app/Cache && chown -R pathway:pathway /app

USER pathway
ENV PATHWAY_HOST=0.0.0.0
ENV PATHWAY_PORT=8000
EXPOSE 8000

CMD ["python", "-m", "pathway_rag.pathway_server"]
