FROM python:3.13-alpine

# Unprivilegierter Benutzer; /data gehört ihm, damit ein neues Volume beschreibbar ist (/geraete: nur für die gemeinsame Geräteliste)
RUN addgroup -g 10001 app && adduser -D -H -u 10001 -G app app \
    && mkdir /data /geraete && chown app:app /data /geraete

WORKDIR /srv
COPY app ./app
COPY extra ./extra
ENV DATA_DIR=/data PORT=8789 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
VOLUME /data
EXPOSE 8789
USER 10001:10001
# Was /healthz prüft und was nicht: README, „Healthcheck“. wget aus BusyBox ist im Image
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --retries=3 \
    CMD wget -q -T 4 -O /dev/null "http://127.0.0.1:${PORT}/healthz" || exit 1
CMD ["python", "-m", "app.server"]
