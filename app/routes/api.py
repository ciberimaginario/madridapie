"""
API REST de Madrid Vertical.

Todos los endpoints devuelven JSON y soportan CORS para reutilización
(criterio valorado por el premio).
"""
import json
from pathlib import Path
from flask import Blueprint, jsonify, request, current_app, abort, send_file
from ..db import query_all, query_one

api_bp = Blueprint("api", __name__)


@api_bp.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


@api_bp.route("/summary")
def api_summary():
    """Hallazgos estadísticos globales (el summary.json pre-calculado)."""
    return jsonify(current_app.summary)


@api_bp.route("/barrios")
def api_barrios():
    """Lista de los 131 barrios con todas sus métricas."""
    rows = query_all("""
        SELECT cod_barrio, nom_barrio, cod_distrito, nom_distrito,
               poblacion, superficie_ha, densidad_hab_ha,
               edad_media, pct_mayores_65, tam_hogar, pct_migrantes,
               renta_persona, renta_hogares, tasa_paro, indice_vuln,
               n_total, n_peatones, n_fallecidos, n_graves,
               tasa_peaton_1000_ano, tasa_total_1000_ano,
               pct_peatones, severidad_por_mil,
               rank_pct_peatones, rank_severidad, rank_tasa_peaton
        FROM barrios ORDER BY cod_barrio
    """)
    return jsonify({"n": len(rows), "barrios": rows})


@api_bp.route("/barrio/<int:cod_barrio>")
def api_barrio_detalle(cod_barrio):
    """Todos los datos e indicadores de un barrio concreto."""
    barrio = query_one("SELECT * FROM barrios WHERE cod_barrio = ?", [cod_barrio])
    if not barrio:
        abort(404)

    evol = query_all("""
        SELECT year, COUNT(*) as n_total,
               COUNT(*) FILTER (WHERE tipo_persona='Peatón') as n_peatones,
               COUNT(*) FILTER (WHERE gravedad_nivel='Fallecido') as n_fallecidos,
               COUNT(*) FILTER (WHERE gravedad_nivel='Grave') as n_graves
        FROM accidentes WHERE cod_barrio = ?
        GROUP BY year ORDER BY year
    """, [cod_barrio])

    return jsonify({
        "barrio": barrio,
        "evolucion_anual": evol,
    })


@api_bp.route("/accidentes")
def api_accidentes():
    """
    Accidentes con filtros: ?cod_barrio=X&year=Y&tipo_persona=Peatón&gravedad=Grave
    Limitado a 5.000 registros por respuesta.
    """
    filters, params = [], []
    if request.args.get("cod_barrio"):
        filters.append("cod_barrio = ?")
        params.append(int(request.args["cod_barrio"]))
    if request.args.get("year"):
        filters.append("year = ?")
        params.append(int(request.args["year"]))
    if request.args.get("tipo_persona"):
        filters.append("tipo_persona = ?")
        params.append(request.args["tipo_persona"])
    if request.args.get("gravedad"):
        filters.append("gravedad_nivel = ?")
        params.append(request.args["gravedad"])

    where = "WHERE " + " AND ".join(filters) if filters else ""
    limit = min(int(request.args.get("limit", 1000)), 5000)

    rows = query_all(f"""
        SELECT num_expediente, fecha, year, hour,
               cod_barrio, nom_barrio, cod_distrito, nom_distrito,
               tipo_accidente, tipo_vehiculo, tipo_persona,
               rango_edad, sexo, gravedad_nivel,
               lat, lon, positiva_alcohol
        FROM accidentes {where}
        ORDER BY fecha DESC
        LIMIT {limit}
    """, params)

    return jsonify({"n": len(rows), "limit": limit, "accidentes": rows})


@api_bp.route("/correlaciones")
def api_correlaciones():
    """Correlaciones completas entre predictores y outcomes."""
    return jsonify(current_app.summary["correlaciones_completas"])


@api_bp.route("/modelo")
def api_modelo():
    """Resultados de la regresión OLS y el modelo Random Forest."""
    return jsonify({
        "ols": current_app.summary["modelo_ols"],
        "random_forest": current_app.summary["modelo_rf"],
    })


@api_bp.route("/serie_anual")
def api_serie_anual():
    rows = query_all("SELECT * FROM serie_anual ORDER BY year")
    return jsonify(rows)


@api_bp.route("/serie_horaria")
def api_serie_horaria():
    rows = query_all("SELECT * FROM serie_horaria ORDER BY hour")
    return jsonify(rows)


@api_bp.route("/geojson")
def api_geojson():
    """Devuelve el GeoJSON de los 131 barrios con métricas embebidas."""
    return send_file(current_app.config["GEOJSON_PATH"],
                      mimetype="application/geo+json")


@api_bp.route("/descarga/<formato>")
def api_descarga(formato):
    """Descarga el dataset completo de barrios en CSV o JSON."""
    if formato not in ("csv", "json"):
        abort(404)
    rows = query_all("SELECT * FROM barrios ORDER BY cod_barrio")
    if formato == "json":
        return jsonify(rows)
    # CSV
    import io, csv
    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    from flask import Response
    return Response(output.getvalue(), mimetype="text/csv",
                     headers={"Content-Disposition": "attachment; filename=madrid-vertical-barrios.csv"})
