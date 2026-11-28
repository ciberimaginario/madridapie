"""
Rutas HTML (páginas Jinja2) de Madrid Vertical.
"""
from flask import Blueprint, render_template, abort, request
from ..db import query_all, query_one, query_df

pages_bp = Blueprint("pages", __name__)


@pages_bp.route("/")
def reportaje():
    """Reportaje narrativo (Civio-style) — nueva portada."""
    barrios = query_all("""
        SELECT cod_barrio, nom_barrio, cod_distrito, nom_distrito,
               poblacion, n_total, n_peatones, n_fallecidos, n_graves,
               pct_peatones, severidad_por_mil, tasa_peaton_1000_ano,
               renta_persona, renta_hogares, tasa_paro, indice_vuln,
               densidad_hab_ha, pct_migrantes,
               ancho_medio_pond, n_carriles_pond, densidad_cruces_km2,
               intensidad_media, intensidad_hora_punta, carga_media, vmed_pond
        FROM barrios
        ORDER BY cod_barrio
    """)
    return render_template("reportaje.html", barrios=barrios)


@pages_bp.route("/datos")
def datos():
    """Dashboard de datos (la antigua portada)."""
    return render_template("datos.html")


@pages_bp.route("/portada")
def portada_alias():
    """Alias de /datos para compatibilidad con la versión anterior."""
    return render_template("datos.html")


@pages_bp.route("/mapa")
def mapa():
    """Mapa coroplético interactivo de los 131 barrios."""
    return render_template("mapa.html")


@pages_bp.route("/ranking")
def ranking():
    """Ranking ordenable + scatter plots entre variables."""
    barrios = query_all("""
        SELECT cod_barrio, nom_barrio, cod_distrito, nom_distrito,
               poblacion, n_total, n_peatones, n_fallecidos, n_graves,
               pct_peatones, severidad_por_mil, tasa_peaton_1000_ano,
               tasa_total_1000_ano,
               renta_persona, renta_hogares, tasa_paro, indice_vuln,
               densidad_hab_ha, pct_migrantes,
               ancho_medio_pond, n_carriles_pond, densidad_cruces_km2,
               intensidad_media, intensidad_hora_punta, carga_media, vmed_pond,
               rank_pct_peatones, rank_severidad
        FROM barrios
        ORDER BY pct_peatones DESC
    """)
    return render_template("ranking.html", barrios=barrios)


@pages_bp.route("/barrio/<int:cod_barrio>")
def ficha_barrio(cod_barrio):
    """Ficha individual de un barrio."""
    barrio = query_one("SELECT * FROM barrios WHERE cod_barrio = ?", [cod_barrio])
    if not barrio:
        abort(404)

    # Accidentes del barrio (últimos 1000 para evitar excesiva carga)
    accidentes = query_all("""
        SELECT fecha, year, hour, tipo_accidente, tipo_vehiculo, tipo_persona,
               gravedad_nivel, lat, lon
        FROM accidentes WHERE cod_barrio = ?
        ORDER BY fecha DESC
        LIMIT 2000
    """, [cod_barrio])

    # Evolución anual del barrio
    evolucion = query_all("""
        SELECT year,
               COUNT(*) as n_total,
               COUNT(*) FILTER (WHERE tipo_persona = 'Peatón') as n_peatones,
               COUNT(*) FILTER (WHERE gravedad_nivel = 'Fallecido') as n_fallecidos,
               COUNT(*) FILTER (WHERE gravedad_nivel = 'Grave') as n_graves
        FROM accidentes WHERE cod_barrio = ?
        GROUP BY year ORDER BY year
    """, [cod_barrio])

    # Por tipo de accidente
    por_tipo = query_all("""
        SELECT tipo_accidente, COUNT(*) as n
        FROM accidentes WHERE cod_barrio = ?
        GROUP BY tipo_accidente ORDER BY n DESC
        LIMIT 8
    """, [cod_barrio])

    # Por franja horaria
    por_hora = query_all("""
        SELECT hour,
               COUNT(*) as n_total,
               COUNT(*) FILTER (WHERE tipo_persona = 'Peatón') as n_peatones
        FROM accidentes WHERE cod_barrio = ?
        GROUP BY hour ORDER BY hour
    """, [cod_barrio])

    return render_template("ficha.html",
                            barrio=barrio,
                            accidentes=accidentes,
                            evolucion=evolucion,
                            por_tipo=por_tipo,
                            por_hora=por_hora)


@pages_bp.route("/metodologia")
def metodologia():
    """Metodología y fuentes de datos."""
    return render_template("metodologia.html")


@pages_bp.route("/inmersivo")
def inmersivo():
    """Sección con iframe de Flow Immersive."""
    return render_template("inmersivo.html")


@pages_bp.route("/api/docs")
def api_docs():
    """Documentación de la API REST."""
    return render_template("api_docs.html")
