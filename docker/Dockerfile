FROM python:3.12-slim

LABEL maintainer="Ciberimaginario URJC"
LABEL project="madrid-vertical"
LABEL version="1.0"

# Paquetes del sistema imprescindibles para reportlab (fuentes) y GEOS (spatial)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libfreetype6 \
    fontconfig \
    fonts-dejavu \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependencias Python
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Código de la aplicación
COPY app/ ./app/
COPY wsgi.py gunicorn_config.py ./

# Usuario no-root (buena práctica de seguridad)
RUN addgroup --system app && adduser --system --group app && \
    chown -R app:app /app
USER app

# Healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://localhost:5080/ > /dev/null || exit 1

EXPOSE 5080

CMD ["gunicorn", "-c", "gunicorn_config.py", "wsgi:application"]
