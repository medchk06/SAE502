FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends freeradius-utils \
 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY probe.py /app/probe.py
RUN useradd --system --uid 10001 probe
USER probe
EXPOSE 9100
CMD ["python", "/app/probe.py"]
