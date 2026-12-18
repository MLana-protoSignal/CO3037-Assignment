FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/* \
 && groupadd -g 10001 gateway && useradd -u 10001 -g gateway -M gateway && mkdir /data && chown gateway:gateway /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY gateway gateway
COPY ai ai
USER gateway
CMD ["python","-m","gateway.main"]
