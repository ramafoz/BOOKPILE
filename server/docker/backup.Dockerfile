FROM postgres:17.6-trixie AS postgres-tools

FROM python:3.13.18-slim-trixie AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /build
COPY server/pyproject.toml ./
COPY server/src ./src
RUN python -m venv --without-pip /opt/bookpile \
    && python -m pip --python /opt/bookpile install . \
    && python -m pip --python /opt/bookpile check

FROM python:3.13.18-slim-trixie AS runtime
RUN python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.13/ensurepip
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/bookpile/bin:$PATH
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libpq5 libzstd1 liblz4-1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 bookpile \
    && useradd --system --uid 10001 --gid bookpile --home-dir /nonexistent --shell /usr/sbin/nologin bookpile \
    && mkdir -p /opt/bookpile /var/lib/bookpile/operational-backups \
    && chown -R bookpile:bookpile /opt/bookpile /var/lib/bookpile
COPY --from=postgres-tools /usr/lib/postgresql/17/bin/pg_dump /usr/local/bin/pg_dump
COPY --from=postgres-tools /usr/lib/postgresql/17/bin/pg_restore /usr/local/bin/pg_restore
COPY --from=builder /opt/bookpile /opt/bookpile
USER 10001:10001
RUN python -c "import sqlite3, sys; assert sys.prefix == '/opt/bookpile' and sqlite3.sqlite_version_info >= (3, 46, 1)" \
    && /usr/local/bin/python -c "from importlib.util import find_spec; assert not find_spec('pip') and not find_spec('ensurepip')" \
    && python -c "from importlib.util import find_spec; assert not find_spec('pip')" \
    && pg_dump --version && pg_restore --version \
    && bookpile-operational-backup --help >/dev/null
ENTRYPOINT ["bookpile-operational-backup"]
CMD ["--help"]
