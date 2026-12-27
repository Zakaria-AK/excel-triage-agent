FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY contracts/ contracts/
COPY data/clean/ data/clean/
COPY scripts/serve.py scripts/
COPY src/ src/

RUN useradd --create-home app && mkdir outbox && chown app outbox
USER app

# all interfaces inside the container; docker-compose.yml decides who can reach it
ENV HOST=0.0.0.0
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=3)"]
CMD ["python", "scripts/serve.py"]
