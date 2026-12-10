FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY . /app

# Editable install: the app locates config/ and data/ relative to the source tree.
RUN pip install -e . pytest

# Output directories exist even if they are mounted over.
RUN mkdir -p logs traces reports

ENTRYPOINT ["salesops"]
CMD ["--help"]