FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends less && rm -rf /var/lib/apt/lists/*

RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Starting repository: pallets/click pinned to the verified baseline commit (never modified by the factory).
RUN git clone --quiet https://github.com/pallets/click.git /app \
    && git -C /app checkout --quiet --detach cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && git -C /app config user.email agent@example.com \
    && git -C /app config user.name agent

WORKDIR /app
RUN pip install --no-cache-dir -e . pytest==9.2.0
