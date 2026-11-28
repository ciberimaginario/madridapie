#!/bin/bash
# =============================================================================
# Madrid Vertical · Deploy script
# Ejecutar en el VPS como usuario con permisos sobre docker y /etc/nginx
# =============================================================================
set -e

PROJECT_DIR="${PROJECT_DIR:-/opt/madrid-vertical}"
NGINX_CONF_SRC="${PROJECT_DIR}/docker/nginx-madrid-vertical.conf"
NGINX_CONF_DST="/etc/nginx/sites-available/madrid-vertical.conf"
NGINX_CONF_LNK="/etc/nginx/sites-enabled/madrid-vertical.conf"

echo "==> Madrid Vertical · Deploy"
echo "    Directorio del proyecto: ${PROJECT_DIR}"
echo

# 1. Validar que estamos en el directorio correcto
if [ ! -f "${PROJECT_DIR}/docker-compose.yml" ]; then
    echo "❌ No se encuentra docker-compose.yml en ${PROJECT_DIR}"
    echo "   Clona el proyecto primero: git clone ... ${PROJECT_DIR}"
    exit 1
fi

cd "${PROJECT_DIR}"

# 2. Validar que los datos existen
if [ ! -f "app/static/data/madrid_vertical.duckdb" ]; then
    echo "❌ Falta app/static/data/madrid_vertical.duckdb"
    echo "   Ejecuta el ETL primero: python3 etl/03_build_database.py"
    exit 1
fi

# 3. .env con secretos si no existe
if [ ! -f ".env" ]; then
    echo "==> Generando .env con SECRET_KEY aleatoria"
    cat > .env <<EOF
SECRET_KEY=$(openssl rand -hex 32)
FLOW_URL=https://flow.gl/flow/CAMBIAR-POR-URL-REAL
EOF
    echo "    Edita .env y pon tu URL de Flow Immersive"
fi

# 4. Build y start
echo "==> Building image..."
docker compose build

echo "==> Starting container..."
docker compose up -d

# Esperar a que esté saludable
echo "==> Esperando a que la app arranque..."
for i in {1..30}; do
    if docker compose exec -T madrid-vertical curl -sf http://localhost:5080/ > /dev/null 2>&1; then
        echo "    ✓ App activa"
        break
    fi
    sleep 1
done

# 5. Nginx
if [ -f "${NGINX_CONF_SRC}" ]; then
    echo "==> Configurando Nginx..."
    sudo cp "${NGINX_CONF_SRC}" "${NGINX_CONF_DST}"
    if [ ! -L "${NGINX_CONF_LNK}" ]; then
        sudo ln -s "${NGINX_CONF_DST}" "${NGINX_CONF_LNK}"
        echo "    ✓ Enlace creado en sites-enabled"
    fi
    sudo nginx -t && sudo systemctl reload nginx
    echo "    ✓ Nginx recargado"
fi

echo
echo "==> Deploy completado"
echo
echo "   Comprueba:"
echo "     docker compose ps"
echo "     docker compose logs --tail=50 madrid-vertical"
echo "     curl -I https://madrid-vertical.ciberimaginario.cloud"
echo
