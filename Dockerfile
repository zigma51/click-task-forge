# Environment for running the factory itself (not the generated tasks; those have their own environment/Dockerfile)
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates make less \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /forge
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt harbor==0.25.0
RUN git clone --quiet https://github.com/pallets/click.git /tmp/click && git -C /tmp/click checkout --quiet cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 && pip install --no-cache-dir -e /tmp/click
COPY . .
CMD ["make", "all", "CLICK=/tmp/click"]
