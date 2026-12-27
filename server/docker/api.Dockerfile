FROM python:3.13.18-slim-trixie AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /build
COPY server/pyproject.toml ./
COPY server/src ./src
RUN python -m venv --without-pip /opt/bookpile \
    && python -m pip --python /opt/bookpile install . \
    && python -m pip --python /opt/bookpile check

FROM python:3.13.18-slim-trixie AS runtime
RUN python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.13/ensurepip

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/bookpile/bin:$PATH

RUN groupadd --system --gid 10001 bookpile \
    && useradd --system --uid 10001 --gid bookpile --home-dir /nonexistent --shell /usr/sbin/nologin bookpile \
    && mkdir -p /opt/bookpile /var/lib/bookpile/private-objects /var/lib/bookpile/import-staging /var/lib/bookpile/export-staging \
    && chown -R bookpile:bookpile /opt/bookpile /var/lib/bookpile

COPY --from=builder /opt/bookpile /opt/bookpile

WORKDIR /app
COPY --chown=bookpile:bookpile server/alembic.ini ./alembic.ini
COPY --chown=bookpile:bookpile server/migrations ./migrations
COPY server/deploy/bootstrap_database.py /app/bootstrap_database.py
COPY --chmod=0755 server/deploy/provision-bookpile-database-roles.py /usr/local/bin/bookpile-database-roles
COPY --chmod=0755 server/deploy/check-bookpile-database-roles.py /usr/local/bin/bookpile-database-role-check

USER 10001:10001
RUN python -c "import sqlite3, sys; assert sys.prefix == '/opt/bookpile' and sqlite3.sqlite_version_info >= (3, 46, 1)" \
    && /usr/local/bin/python -c "from importlib.util import find_spec; assert not find_spec('pip') and not find_spec('ensurepip')" \
    && python -c "from importlib.util import find_spec; assert not find_spec('pip')" \
    && alembic --version && uvicorn --version \
    && python -c "from bookpile_server.main import app"
EXPOSE 8100
CMD ["uvicorn", "bookpile_server.main:app", "--host", "0.0.0.0", "--port", "8100", "--workers", "2", "--no-access-log", "--no-proxy-headers"]

