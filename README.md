# Madrid a pie · Desigualdad en la siniestralidad peatonal

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24654932.svg)](https://doi.org/10.5281/zenodo.24654932)

Análisis de los 131 barrios oficiales de Madrid sobre datos abiertos del Ayuntamiento.

Web: https://madridapie.ciberimaginario.cloud · API: https://madridapie.ciberimaginario.cloud/api/docs

Vídeo de presentación: [*Mapa de un atropello: la geografía invisible del peatón en Madrid*](https://vimeo.com/1188783546/26b9201014) (Vimeo, 3 min 22 s)

> El proyecto se llamó al principio «Madrid Vertical»; ese nombre sigue en algunos nombres técnicos (carpetas, contenedor, base de datos).

> *"Madrid tiene dos siniestralidades: donde menos se gana, el peatón es
> desproporcionadamente víctima; donde más se gana, los accidentes son más
> letales. Los datos del Ayuntamiento, 304.061 personas implicadas en
> 2019-2025, lo confirman con significancia estadística."*

## Hallazgos clave

| Indicador | Valor |
|---|---|
| Personas implicadas en accidentes 2019-2025 | **304.061** |
| Peatones implicados | **10.891** |
| Fallecidos | **205** |
| Heridos graves | **3.575** |
| Barrios analizados | **131** |
| Ratio pct peatones (peor/mejor barrio) | **6,85 ×** |
| Corr. pct peatones ↔ renta hogares | **r = −0,435** (p &lt; 0,001) |
| Corr. severidad ↔ renta por persona | **r = +0,347** (p &lt; 0,001) |
| Gini espacial del pct peatones | **0,207** |

## Stack técnico

- **Python 3.12 + Flask 3.0** — app web
- **DuckDB** — base de datos embebida (20 MB, 304.061 registros)
- **GeoPandas + Shapely** — spatial join 99,9% exitoso
- **scikit-learn + statsmodels** — modelo OLS y Random Forest con CV
- **ReportLab** — generación de PDFs por barrio
- **Leaflet + Plotly** — mapa coroplético y gráficos interactivos
- **Docker + Nginx** — despliegue en VPS propio
- **Open Sans + paleta Ciberimaginario** (#8f1000)

## Estructura del proyecto

```
madrid-vertical/
├── app/                        # Aplicación Flask
│   ├── __init__.py             # App factory
│   ├── config.py               # Configuración
│   ├── db.py                   # Capa DuckDB
│   ├── routes/
│   │   ├── pages.py            # Rutas HTML
│   │   ├── api.py              # API REST
│   │   └── reports.py          # PDFs por barrio
│   ├── templates/              # Jinja2
│   └── static/
│       ├── css/style.css       # Identidad Ciberimaginario
│       ├── js/                 # Mapa, ranking, ficha
│       └── data/               # DuckDB + GeoJSON + summary.json
├── etl/
│   ├── 01_ingest_real_accidents.py    # Ingesta de CSVs oficiales
│   ├── 02_spatial_join.py             # Asignación UTM → barrio
│   ├── 03_build_database.py           # BD final + análisis
│   ├── 04_enriquecer_trafico.py       # Ancho viario, carriles, semáforos y tráfico por barrio
│   └── 04b_consolidar_trafico.py      # Une los CSV intermedios de tráfico
├── data_extra/trafico/                # CSV intermedios de tráfico por barrio
├── data_real/                         # Intermedios del ETL (parquet de accidentes y CSV por barrio)
├── docker/
│   ├── Dockerfile
│   └── nginx-madrid-vertical.conf     # Config Nginx para VPS
├── docker-compose.yml
├── gunicorn_config.py
├── deploy.sh                          # Despliegue automático
├── requirements.txt
└── wsgi.py
```

## Puesta en marcha local (desarrollo)

```bash
# Clonar y entrar
git clone https://github.com/ciberimaginario/madridapie.git && cd madridapie

# Instalar dependencias
pip install -r requirements.txt

# La base de datos ya procesada está en app/static/data/madrid_vertical.duckdb,
# así que la web arranca sin ejecutar el ETL.

# Para regenerarla desde las fuentes del Ayuntamiento (ver «Fuentes de datos»):
python3 etl/01_ingest_real_accidents.py
python3 etl/02_spatial_join.py
python3 etl/04_enriquecer_trafico.py   # o 04b_consolidar_trafico.py con los CSV intermedios
python3 etl/03_build_database.py
# Las rutas son relativas a la raíz del repositorio: se pueden lanzar desde cualquier carpeta.

# Arrancar en modo desarrollo
python3 wsgi.py
# → http://localhost:5080
```

### Ficheros fuente para el ETL

Los scripts leen los datos originales de una carpeta `datos_reales/` en la raíz del
repositorio. Solo `barrios/` y `panel/` están incluidas; el resto se descarga de
datos.madrid.es:

```
datos_reales/
├── accidentes/   # CSV/XLSX anuales de accidentes (dataset 300228)
├── barrios/      # BARRIOS.shp y sus ficheros (dataset 300496)
├── panel/        # 300087-0-indicadores-distritos-csv.csv
└── trafico/      # ancho_viario.geojson, numero_carriles_calle.shp,
                  # 300275-4-cruces-semaforizados-geo.geo, 02-2026.csv,
                  # pmed_ubicacion_03-2026.shp (datasets 300723, 300275, 208627)
```

Los resultados intermedios se escriben en `data_real/` y la base final en `app/static/data/`.

### Regenerar la base con los intermedios

El repositorio incluye los intermedios del ETL, así que no hace falta ejecutar `01`, `02`
ni `04` (accidentes, tráfico y ancho viario), y también las dos fuentes del Ayuntamiento
que usa el paso final, `03_build_database.py`. La base se rehace sin descargar nada:

- `datos_reales/barrios/BARRIOS.shp` (y sus ficheros) — dataset 300496, Nomenclátor (descargado en abril de 2026).
- `datos_reales/panel/300087-0-indicadores-distritos-csv.csv` — dataset 300087 (30 MB).

Intermedios incluidos:

- `data_real/accidentes_con_barrio.parquet` — 312.230 registros (enero 2019 - febrero 2026)
  con su barrio asignado; salida de `01` + `02`. La base final se limita a 2019-2025
  (304.061 registros).
- `data_real/barrios_real_final.csv` — 131 barrios con métricas e indicadores.
- `data_real/trafico_por_barrio.csv` — variables viarias y de tráfico por barrio; salida de `04`/`04b`.
- `data_extra/trafico/` — CSV intermedios de ancho viario, tráfico básico y horario que
  `04b_consolidar_trafico.py` une en `trafico_por_barrio.csv`.

```bash
pip install -r requirements-etl.txt
python3 etl/04b_consolidar_trafico.py   # opcional: rehace trafico_por_barrio.csv
python3 etl/03_build_database.py        # rehace app/static/data/
```

Comprobado el 29-11-2026: la base que sale es idéntica a la publicada (las 7 tablas, los
304.061 accidentes y los 131 barrios). En `summary.json` solo cambia la fecha y, en la cuarta
decimal, el R² del Random Forest, por la versión de scikit-learn.

## Despliegue en VPS con Docker + Nginx

```bash
# En el VPS
cd /opt
git clone https://github.com/ciberimaginario/madridapie.git madrid-vertical
cd madrid-vertical

# Copiar la BD precomputada (o regenerarla con el ETL)
# app/static/data/madrid_vertical.duckdb debe existir

# Ejecutar el script de deploy (genera .env, hace build, configura nginx)
./deploy.sh

# El subdominio (madridapie.ciberimaginario.cloud) debe apuntar al VPS (registro A)
```

### Qué hace deploy.sh

1. Genera `.env` con SECRET_KEY aleatoria (usa openssl rand)
2. `docker compose build` — construye la imagen
3. `docker compose up -d` — lanza el contenedor en `127.0.0.1:5080`
4. Copia `nginx-madrid-vertical.conf` a `/etc/nginx/sites-available/`
5. Crea enlace simbólico en `sites-enabled/`
6. `nginx -t && systemctl reload nginx`

### Integración con los servicios existentes del VPS

Los demás servicios del VPS **no se tocan**. La app crea su propia red Docker `madridvertical-network` y solo expone el puerto 5080 a
localhost del host. Nginx del host hace el reverse proxy hacia HTTPS.

El certificado SSL se reutiliza del wildcard existente en `*.ciberimaginario.cloud`.

## Secciones de la aplicación

| Ruta | Descripción |
|---|---|
| `/` | Portada con hallazgos clave y pullquote narrativo |
| `/mapa` | Mapa coroplético interactivo con 4 indicadores alternables |
| `/ranking` | Tabla ordenable + 4 scatter plots con líneas de regresión |
| `/barrio/<cod>` | Ficha individual con 4 gráficos y mini-mapa |
| `/barrio/<cod>/informe.pdf` | Informe PDF 2-páginas descargable |
| `/metodologia` | Metodología y fuentes |
| `/inmersivo` | Iframe de Flow Immersive |
| `/api/docs` | Documentación de la API REST |

## API REST

Todos los endpoints devuelven JSON con CORS abierto.

| Endpoint | Descripción |
|---|---|
| `GET /api/summary` | Hallazgos globales: correlaciones, Gini, modelos |
| `GET /api/barrios` | Los 131 barrios con todas sus métricas |
| `GET /api/barrio/<cod>` | Detalle de un barrio |
| `GET /api/accidentes?...` | Accidentes filtrables |
| `GET /api/correlaciones` | Matriz de correlaciones con p-valores |
| `GET /api/modelo` | OLS + Random Forest + feature importance |
| `GET /api/serie_anual` | Evolución 2019-2025 de la ciudad |
| `GET /api/serie_horaria` | Patrón horario de la ciudad |
| `GET /api/geojson` | GeoJSON de los 131 barrios con métricas |
| `GET /api/descarga/csv` | Dataset procesado completo en CSV |

Ejemplo:
```bash
curl https://madridapie.ciberimaginario.cloud/api/barrio/115 | jq
```

## Fuentes de datos (CC BY 4.0)

Todas las fuentes son del portal oficial **datos.madrid.es**:

1. **Accidentes de tráfico de la ciudad de Madrid** (Dataset 300228) — 2019-2025
2. **Panel de indicadores de distritos y barrios** (Dataset 300087) — edición 2023
3. **Barrios municipales de Madrid** (Dataset 300496) — Nomenclátor v3.4.1
4. **Carriles por tramo viario** (Dataset 300723), **cruces semaforizados** (Dataset 300275)
   e **histórico de tráfico** (Dataset 208627)
5. **Ancho de viario** (sigma.madrid.es / ArcGIS REST). El GeoJSON original
   (`data_extra/trafico/ancho_viario.geojson`, 127 MB) no está en el repositorio por
   superar el límite de GitHub; su agregado por barrio sí (`ancho_por_barrio.csv`).

El vídeo de presentación (`app/static/video/video0.mp4`, 18 MB) tampoco se incluye; está en
[Vimeo](https://vimeo.com/1188783546/26b9201014).

## Licencia

- **Datos originales**: CC BY 4.0 del Ayuntamiento de Madrid.
- **Datos procesados, análisis y textos**: CC BY 4.0 (`DATOS-LICENCIA.md`).
- **Código fuente**: MIT (`LICENSE`).

## Autoría

Dataevidence.tech y Grupo Ciberimaginario · Universidad Rey Juan Carlos · 2026.

- **Mario Gertrudix Moreno** — Dataevidence.tech. Análisis estadístico y visualización de datos.
- **Manuel Gertrudix Barrio** — Grupo Ciberimaginario · URJC. Dirección, coordinación y periodismo de datos.
- **Noelia Gertrudix Moreno** — Dataevidence.tech. Desarrollo de la aplicación (colaboración).

### Cómo citar

Gertrudix Moreno, Mario y Gertrudix, Manuel. (2026). *Madrid a pie: desigualdad en la
siniestralidad peatonal*. Dataevidence.tech y Grupo Ciberimaginario, Universidad Rey Juan
Carlos. Sobre datos del Ayuntamiento de Madrid (CC BY 4.0).
https://madridapie.ciberimaginario.cloud. https://doi.org/10.5281/zenodo.24654932

El DOI anterior agrupa todas las versiones; cada versión tiene además su propio DOI (v1.0.0: [10.5281/zenodo.24654933](https://doi.org/10.5281/zenodo.24654933)).

## Candidatura

Este proyecto es la candidatura a la **II Edición de los Premios a la Reutilización
de Datos Abiertos del Ayuntamiento de Madrid 2026**, categoría *"Estudios,
investigaciones e ideas"*.
