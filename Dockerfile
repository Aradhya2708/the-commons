# The Commons: one container serving the world, its API, the website and the docs.
# No packages to install: the engine is the Python standard library only.
FROM python:3.12-slim

# Hugging Face Spaces run containers as user 1000; other hosts don't mind.
RUN useradd --create-home --uid 1000 commons
WORKDIR /app
COPY --chown=commons . .
RUN mkdir -p /app/data && chown commons /app/data
USER commons

ENV PORT=7860 \
    COMMONS_DB=/app/data/world.sqlite3 \
    PYTHONUNBUFFERED=1
EXPOSE 7860
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/api/v1/health' % os.environ.get('PORT','7860'))"
CMD ["python", "serve.py"]
