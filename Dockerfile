# Pilot image: MCP server + approval inbox on Cloud Run.
# SQLite lives in /tmp and is continuously replicated to Cloud Storage by Litestream,
# so a restart or redeploy restores the approval queue, lessons and audit log.
FROM python:3.12-slim
ARG LITESTREAM_VERSION=v0.3.13
ADD https://github.com/benbjohnson/litestream/releases/download/${LITESTREAM_VERSION}/litestream-${LITESTREAM_VERSION}-linux-amd64.tar.gz /tmp/litestream.tar.gz
RUN tar -C /usr/local/bin -xzf /tmp/litestream.tar.gz && rm /tmp/litestream.tar.gz
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY deploy/litestream.yml /etc/litestream.yml
ENV PORT=8080 COPILOT_STATE=/tmp/state COPILOT_OUT=/data/out PYTHONUNBUFFERED=1
RUN chmod +x deploy/entrypoint.sh
CMD ["deploy/entrypoint.sh"]
