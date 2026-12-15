FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt mkdir /data && chown 10001:10001 /data && chmod 700 /data && pip install --cert /etc/ssl/certs/ca-certificates.crt --no-cache-dir gunicorn==23.0.0
CMD ["gunicorn","--bind=0.0.0.0:8000","--workers=1","--timeout=90","--umask=0077","--forwarded-allow-ips=","gateway:application"]
FROM base AS design
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt sed -i "s/http:/https:/g" /etc/apt/sources.list.d/debian.sources && apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core libpango-1.0-0 libpangoft2-1.0-0 && rm -rf /var/lib/apt/lists/*
COPY sources/design/requirements.txt .
RUN --mount=type=secret,id=ca,mode=0444,target=/etc/ssl/certs/ca-certificates.crt pip install --cert /etc/ssl/certs/ca-certificates.crt --no-cache-dir -r requirements.txt
COPY sources/design/ .
COPY gateway.py snapshot.py .
RUN chmod -R a+rX /app
ENV SERVICE=design AURA_DB=/data/design.db AURA_HTTPS=1
USER 10001:10001
FROM base AS erp
COPY sources/erp/ .
COPY design_link.py .
COPY gateway.py snapshot.py .
RUN chmod -R a+rX /app
ENV SERVICE=erp
USER 10001:10001
FROM caddy:2-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS proxy
COPY --chmod=644 Caddyfile /etc/caddy/Caddyfile
RUN chown -R 1000:1000 /data /config
USER 1000:1000
