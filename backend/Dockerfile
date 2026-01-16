FROM python:3.11-slim

WORKDIR /app

# system deps for spacy model
RUN apt-get update && apt-get install -y build-essential curl git && rm -rf /var/lib/apt/lists/*

COPY ./app/requirements.txt /app/requirements.txt
# Increase pip timeout to reduce transient network timeouts during package download
RUN python -m pip install --upgrade pip setuptools wheel && \
	python -m pip --default-timeout=120 install --no-cache-dir -r /app/requirements.txt

# Install spaCy small English model wheel compatible with spaCy 3.5.x
RUN python -m pip install --no-cache-dir https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.5.0/en_core_web_sm-3.5.0-py3-none-any.whl || true

COPY ./app /app/app

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
