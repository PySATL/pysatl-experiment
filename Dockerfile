ARG WHEEL_STAGE=local-wheel
ARG PYTHON_IMAGE=python:3.12-slim-trixie

FROM ${PYTHON_IMAGE} AS base

# Setup env
ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONFAULTHANDLER=1
ENV PATH=/home/appuser/.local/bin:$PATH
ENV PYSATL_APP_ENV=docker
ENV PYSATL_EXPERIMENT_REGISTRY=/app/user_data/registry.sqlite

# Prepare environment
RUN mkdir /app \
  && apt-get update \
  && apt-get -y install --no-install-recommends libgomp1 libpq5 libcairo2 \
  && apt-get clean \
  && rm -rf /var/lib/apt/lists/* \
  && useradd -u 1000 -U -m -s /bin/bash appuser \
  && chown appuser:appuser /app

WORKDIR /app

# Install project dependencies with Poetry, strictly from poetry.lock.
# NOTE: this stage deliberately runs as root: `poetry install` needs to write
# system packages and compile native extensions (build-essential etc.), which
# the non-root `appuser` cannot do. The runtime stage below switches to
# `appuser` and never runs as root.
FROM base AS python-deps

ENV POETRY_VERSION=2.4.1 \
  POETRY_HOME=/opt/poetry \
  POETRY_VIRTUALENVS_CREATE=false \
  POETRY_NO_INTERACTION=1 \
  PATH=/opt/poetry/bin:$PATH

RUN apt-get update \
  && apt-get -y install --no-install-recommends build-essential libssl-dev git libffi-dev libgfortran5 pkg-config cmake gcc libpq-dev libcairo2-dev curl \
  && apt-get clean \
  && rm -rf /var/lib/apt/lists/* \
  && curl -sSL https://install.python-poetry.org | python3 - --version ${POETRY_VERSION} \
  && poetry --version

# Copy only dependency manifests first for better layer caching: this layer
# is rebuilt only when dependencies change, not on every source edit.
COPY pyproject.toml poetry.lock README.md /app/

# --only main: dev tools (pytest, ruff, mypy, mkdocs) are not needed inside
# the experiment image. poetry.lock is the single source of truth — the exact
# pinned versions (including pysatl-criterion) are respected.
# Two steps for cache efficiency: dependencies first (rebuilt only when the
# lock changes), then the project itself (rebuilt on every source edit, but
# fast since dependencies are already satisfied).
RUN poetry --no-plugins install --no-root --only main --extras postgres

FROM python-deps AS local-wheel
# Project source is small and changes often — copy it last for cache efficiency.
COPY src/pysatl_experiment /app/src/pysatl_experiment
COPY resources /app/resources

# Local Docker contexts exclude .git. Only this stage uses the fallback version.
RUN POETRY_DYNAMIC_VERSIONING_BYPASS="$(poetry --no-plugins version -s)" poetry build --format wheel

# Release builds consume the same tested wheel as PyPI.
FROM scratch AS release-wheel
COPY release-dist/*.whl /app/dist/

FROM ${WHEEL_STAGE} AS selected-wheel

FROM python-deps AS installed
COPY --from=selected-wheel /app/dist/ /app/dist/
RUN python -m pip install --no-deps --no-cache-dir dist/*.whl

# Prune only reviewed test suites before COPY creates the runtime layer.
# Keep numba tests (runtime helpers) and scipy.special.tests (precompute imports).
# Names such as numpy.testing and native *_tests modules are deliberately kept.
RUN find \
    /usr/local/lib/python3.12/site-packages/numpy \
    /usr/local/lib/python3.12/site-packages/scipy \
    /usr/local/lib/python3.12/site-packages/pandas \
    /usr/local/lib/python3.12/site-packages/matplotlib \
    /usr/local/lib/python3.12/site-packages/networkx \
    -path '*/scipy/special/tests' -prune -o \
    -type d -name tests -prune -exec rm -rf '{}' +

# Runtime image: project source + already-resolved environment
FROM base AS runtime-image

COPY --from=installed /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=installed /usr/local/bin /usr/local/bin

# Library caches must also work when --user overrides appuser's UID.
ENV NUMBA_CACHE_DIR=/tmp/pysatl-numba-cache
ENV MPLCONFIGDIR=/tmp/pysatl-matplotlib

USER appuser

RUN mkdir -p /app/user_data /app/locks

ENTRYPOINT ["experiment"]
CMD ["--help"]
