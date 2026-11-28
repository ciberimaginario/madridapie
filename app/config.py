"""Configuración central de Madrid a pie."""
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "madridapie-dev-key-change-in-production")

    # Rutas de datos
    DATA_DIR     = ROOT / "app" / "static" / "data"
    DB_PATH      = str(DATA_DIR / "madrid_vertical.duckdb")
    GEOJSON_PATH = str(DATA_DIR / "barrios.geojson")
    SUMMARY_PATH = str(DATA_DIR / "summary.json")

    # Identidad
    SITE_NAME     = "MADRID A PIE"
    SITE_SUBTITLE = "Desigualdad en la siniestralidad peatonal"
    GROUP_NAME    = "Ciberimaginario (URJC) · Dataevidence.tech"

    # Logos Ciberimaginario (URLs públicas)
    LOGO_CIBERIMAGINARIO_COLOR = "https://events.ciberimaginario.es/wp-content/uploads/2024/06/Logo-Ciberimaginario_EN.png"
    LOGO_CIBERIMAGINARIO_WHITE = "/static/img/logo-ciberimaginario-blanco.png"

    # Flow Immersive — URL embed (el parámetro ?embed=true es necesario)
    FLOW_URL = os.environ.get("FLOW_URL",
        "https://a.flow.gl/flow/ohttwii?embed=true")

    # Paleta Ciberimaginario
    COLOR_PRIMARY   = "#8f1000"
    COLOR_ACCENT    = "#b1040e"
    COLOR_SECONDARY = "#333333"
    COLOR_TERTIARY  = "#666666"
    COLOR_LIGHT     = "#eeeeee"
