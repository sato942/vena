# SPDX-License-Identifier: AGPL-3.0-only
FROM python:3.12-slim-trixie
WORKDIR /opt/rook
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ROOK_DATA_DIR=/data ROOK_CONTAINER=1 XDG_CACHE_HOME=/opt/rook/cache
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
# The pinned SDK verifies the platform-specific SQLite archive before extraction.
RUN python -m simplex_chat install && python -c "from simplex_chat import _native; _native.lib_for('sqlite')"
RUN groupadd --gid 10001 rook && useradd --uid 10001 --gid rook --home-dir /data --no-create-home rook
RUN install -d -m 0700 -o rook -g rook /data
COPY *.py LICENSE ./
COPY web/ ./web/
USER 10001:10001
RUN python app.py --check-runtime
EXPOSE 18473
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:18473/health', timeout=3).close()"]
ENTRYPOINT ["python","app.py","--headless"]
CMD ["--connect"]
