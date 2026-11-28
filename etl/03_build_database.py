"""
ETL 03 — Construcción de la BD DuckDB final con TODAS las tablas
que la aplicación Flask consumirá.

Input:
  - data_real/accidentes_con_barrio.parquet (312.061 registros con barrio asignado)
  - data_real/barrios_real_final.csv        (131 barrios con métricas e indicadores)
  - datos_reales/barrios/BARRIOS.shp (geometría oficial)
  - datos_reales/panel/300087-0-indicadores-distritos-csv.csv

Output:
  - app/static/data/madrid_vertical.duckdb   (BD consumida por Flask)
  - app/static/data/barrios.geojson          (para Leaflet)
  - app/static/data/summary.json             (hallazgos globales para la portada)
"""

import json
import pandas as pd
import numpy as np
import geopandas as gpd
from pathlib import Path
from scipy import stats
import duckdb
import warnings
warnings.filterwarnings("ignore")

import statsmodels.api as sm
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import KFold, cross_val_score
from sklearn.inspection import permutation_importance

ROOT = Path(__file__).resolve().parent.parent  # raíz del repositorio
FUENTES = ROOT / "datos_reales"  # ficheros originales del Ayuntamiento (no van en git)
DATA_REAL = ROOT / "data_real"
PANEL_CSV = FUENTES / "panel" / "300087-0-indicadores-distritos-csv.csv"
SHP_PATH  = str(FUENTES / "barrios" / "BARRIOS.shp")

OUT_DB    = ROOT / "app/static/data/madrid_vertical.duckdb"
OUT_GEO   = ROOT / "app/static/data/barrios.geojson"
OUT_JSON  = ROOT / "app/static/data/summary.json"
OUT_DB.parent.mkdir(parents=True, exist_ok=True)

ANOS = [2019, 2020, 2021, 2022, 2023, 2024, 2025]


def gini(v):
    v = np.array(sorted([x for x in v if not np.isnan(x) and x > 0]))
    n = len(v)
    if n == 0: return 0.0
    return (2 * np.sum(np.arange(1, n+1) * v) - (n+1) * v.sum()) / (n * v.sum())


def main():
    print("=" * 72)
    print("ETL 03 — Construcción de la BD DuckDB definitiva")
    print("=" * 72)

    # ------------------------------------------------------------
    # 1. Cargar accidentes con barrio
    # ------------------------------------------------------------
    print("\n[1/7] Cargando accidentes con barrio…")
    acc = pd.read_parquet(DATA_REAL / "accidentes_con_barrio.parquet")
    acc = acc.dropna(subset=["COD_BAR"])
    acc = acc[acc["year"].isin(ANOS)].copy()
    acc["cod_barrio"] = acc["COD_BAR"].astype(str).str.lstrip("0").astype(int)
    acc["cod_distrito"] = acc["CODDIS"].astype(int)
    acc["nom_barrio"] = acc["NOMBRE"]
    acc["nom_distrito"] = acc["NOMDIS"]
    acc["lat"] = acc["coordenada_y_utm"]  # se sustituirán por WGS84 en el JSON
    acc["lon"] = acc["coordenada_x_utm"]
    print(f"      {len(acc):,} registros, {len(ANOS)} años, {acc['cod_barrio'].nunique()} barrios")

    # ------------------------------------------------------------
    # 2. Cargar geometrías (en UTM y WGS84)
    # ------------------------------------------------------------
    print("\n[2/7] Cargando geometrías oficiales de 131 barrios…")
    gdf_utm = gpd.read_file(SHP_PATH)
    gdf_utm["cod_barrio"] = gdf_utm["COD_BAR"].astype(str).str.lstrip("0").astype(int)
    gdf_wgs = gdf_utm.to_crs("EPSG:4326")
    print(f"      {len(gdf_utm)} barrios, CRS original: {gdf_utm.crs}")

    # ------------------------------------------------------------
    # 3. Cargar panel de indicadores y extraer por barrio
    # ------------------------------------------------------------
    print("\n[3/7] Cargando Panel de Indicadores…")
    panel = pd.read_csv(PANEL_CSV, sep=";", encoding="utf-8-sig", low_memory=False)
    panel["valor_num"] = pd.to_numeric(
        panel["valor_indicador"].astype(str).str.replace(",", "."), errors="coerce"
    )

    def fetch(nombre):
        d = panel[(panel["indicador_completo"] == nombre) & panel["cod_barrio"].notna()].copy()
        if len(d) == 0: return {}
        d = d[d["año"] == d["año"].max()]
        d = d.drop_duplicates(subset=["cod_barrio"], keep="first")
        return dict(zip(d["cod_barrio"].astype(int), d["valor_num"]))

    indicadores_map = {
        "poblacion":          "Número habitantes",
        "superficie_ha":      "Superficie (ha.)",
        "densidad_hab_ha":    "Población densidad (hab./ha.)",
        "edad_media":         "Edad media de la población",
        "pct_mayores_65":     "Porcentaje de envejecimiento (población mayor de 65 años/población total)",
        "tam_hogar":          "Tamaño medio del hogar",
        "pct_migrantes":      "Proporción de personas migrantes (personas extranjeras menos UE y resto países de OCDE / población total)",
        "renta_hogares":      "Renta neta media anual de los hogares (Urban Audit)",
        "renta_persona":      "Renta media disponible por persona",
        "tasa_paro":          "Tasa absoluta de paro registrado (febrero)",
        "indice_vuln":        "Índice de vulnerabilidad territorial",
    }

    # ------------------------------------------------------------
    # 4. Construir tabla BARRIOS con agregados + panel
    # ------------------------------------------------------------
    print("\n[4/7] Construyendo tabla barrios…")
    agg = acc.groupby(["cod_barrio", "nom_barrio", "cod_distrito", "nom_distrito"]).agg(
        n_total=("num_expediente", "count"),
        n_peatones=("tipo_persona", lambda s: (s == "Peatón").sum()),
        n_fallecidos=("gravedad_nivel", lambda s: (s == "Fallecido").sum()),
        n_graves=("gravedad_nivel", lambda s: (s == "Grave").sum()),
        n_alcohol=("positiva_alcohol", lambda s: (s == "S").sum()),
    ).reset_index()

    # Añadir indicadores del panel
    for alias, nombre in indicadores_map.items():
        mapa = fetch(nombre)
        agg[alias] = agg["cod_barrio"].map(mapa)

    # ------------------------------------------------------------
    # 4b. Enriquecer con datos viarios y de tráfico (NUEVO)
    # ------------------------------------------------------------
    trafico_csv = DATA_REAL / "trafico_por_barrio.csv"
    if trafico_csv.exists():
        df_trf = pd.read_csv(trafico_csv)
        cols_trf = [c for c in df_trf.columns
                    if c not in ("nom_barrio",) and c != "cod_barrio"]
        agg = agg.merge(df_trf[["cod_barrio"] + cols_trf],
                          on="cod_barrio", how="left")
        n_trf = sum(agg[c].notna().any() for c in cols_trf)
        print(f"      ✓ Enriquecimiento viario: {n_trf} variables nuevas")
    else:
        print(f"      ⚠ {trafico_csv.name} no existe — sin enriquecimiento viario")

    # Tasas normalizadas
    n_años = len(ANOS)
    agg["tasa_peaton_1000_ano"]   = (agg["n_peatones"] / agg["poblacion"] * 1000 / n_años).round(4)
    agg["tasa_total_1000_ano"]    = (agg["n_total"] / agg["poblacion"] * 1000 / n_años).round(4)
    agg["tasa_fallecidos_100k_ano"] = (agg["n_fallecidos"] / agg["poblacion"] * 100000 / n_años).round(4)
    agg["pct_peatones"]            = (agg["n_peatones"] / agg["n_total"] * 100).round(3)
    agg["severidad_por_mil"]       = ((agg["n_fallecidos"] + agg["n_graves"]) / agg["n_total"] * 1000).round(3)
    agg["pct_alcohol"]             = (agg["n_alcohol"] / agg["n_total"] * 100).round(3)

    # Z-scores para los 3 indicadores clave (fáciles de comparar)
    for col in ["pct_peatones", "severidad_por_mil", "tasa_peaton_1000_ano"]:
        mu, sd = agg[col].mean(), agg[col].std()
        agg[f"{col}_z"] = ((agg[col] - mu) / sd).round(3)

    # Rankings
    agg["rank_pct_peatones"]    = agg["pct_peatones"].rank(ascending=False, method="min").astype(int)
    agg["rank_severidad"]       = agg["severidad_por_mil"].rank(ascending=False, method="min").astype(int)
    agg["rank_tasa_peaton"]     = agg["tasa_peaton_1000_ano"].rank(ascending=False, method="min").astype(int)

    print(f"      {len(agg)} barrios × {len(agg.columns)} columnas")

    # ------------------------------------------------------------
    # 5. Regresión OLS y Random Forest
    # ------------------------------------------------------------
    print("\n[5/7] Modelos estadísticos…")

    # Features socioeconómicas (modelo base)
    features_socio = ["renta_persona", "renta_hogares", "tasa_paro", "indice_vuln",
                      "densidad_hab_ha", "pct_migrantes", "pct_mayores_65"]

    # Features viarias (si están disponibles)
    features_viario = []
    for col in ["ancho_medio_pond", "n_carriles_pond", "densidad_cruces_km2",
                "intensidad_media", "carga_media", "vmed_pond"]:
        if col in agg.columns and agg[col].notna().sum() > 50:
            features_viario.append(col)

    # Modelo combinado: solo barrios con todos los datos
    features = features_socio + features_viario
    print(f"      Features socio: {len(features_socio)}")
    print(f"      Features viario: {len(features_viario)} ({features_viario})")
    df_model = agg.dropna(subset=features + ["pct_peatones", "severidad_por_mil"]).copy()
    print(f"      n con todos los predictores: {len(df_model)}")

    ols_results = {}
    for outcome in ["pct_peatones", "severidad_por_mil"]:
        X = df_model[features].copy()
        X_std = (X - X.mean()) / X.std()
        X_std = sm.add_constant(X_std)
        y = df_model[outcome]
        ols = sm.OLS(y, X_std).fit()
        ols_results[outcome] = {
            "r2": float(round(ols.rsquared, 4)),
            "r2_adj": float(round(ols.rsquared_adj, 4)),
            "f_pvalue": float(ols.f_pvalue),
            "f_statistic": float(round(ols.fvalue, 3)),
            "n": int(ols.nobs),
            "df_residuals": int(ols.df_resid),
            "df_predictors": int(ols.df_model),
            "n_significant_predictors": int(sum(1 for v in ols.params.index
                                                if v != "const" and ols.pvalues[v] < 0.05)),
            "coefs": [
                {"var": v, "beta": float(round(ols.params[v], 4)),
                 "pvalue": float(ols.pvalues[v])}
                for v in ols.params.index
            ],
        }
    print(f"      OLS pct_peatones:   R²adj = {ols_results['pct_peatones']['r2_adj']:.3f}")
    print(f"      OLS severidad:      R²adj = {ols_results['severidad_por_mil']['r2_adj']:.3f}")

    # Random Forest (muy regularizado — 131 observaciones, riesgo de overfitting)
    rf_results = {}
    for outcome in ["pct_peatones", "severidad_por_mil"]:
        X = df_model[features].values
        y = df_model[outcome].values
        rf = RandomForestRegressor(n_estimators=300,
                                     max_depth=3,
                                     min_samples_leaf=8,
                                     min_samples_split=15,
                                     max_features=3,
                                     random_state=42, n_jobs=1)
        cv = KFold(5, shuffle=True, random_state=42)
        scores = cross_val_score(rf, X, y, cv=cv, scoring="r2", n_jobs=1)
        rf.fit(X, y)
        perm = permutation_importance(rf, X, y, n_repeats=10, random_state=42, n_jobs=1)
        rf_results[outcome] = {
            "r2_cv_mean": float(round(scores.mean(), 4)),
            "r2_cv_std":  float(round(scores.std(), 4)),
            "feature_importance": [
                {"var": features[i], "importance": float(round(perm.importances_mean[i], 4))}
                for i in np.argsort(-perm.importances_mean)
            ],
        }
        # Predicciones por barrio (para la ficha individual)
        agg[f"{outcome}_predicho"] = np.nan
        preds_idx = df_model.index
        agg.loc[preds_idx, f"{outcome}_predicho"] = rf.predict(X).round(3)
        agg[f"{outcome}_residuo"] = (agg[outcome] - agg[f"{outcome}_predicho"]).round(3)

    print(f"      RF pct_peatones:    R²cv = {rf_results['pct_peatones']['r2_cv_mean']:.3f}")
    print(f"      RF severidad:       R²cv = {rf_results['severidad_por_mil']['r2_cv_mean']:.3f}")

    # ------------------------------------------------------------
    # 6. Correlaciones y Gini
    # ------------------------------------------------------------
    print("\n[6/7] Correlaciones y Gini…")
    # Lista ampliada: socio + viario + tam_hogar
    predictors = features_socio + ["tam_hogar"] + [c for c in [
        "ancho_medio_pond", "n_carriles_pond", "pct_calles_3plus_carriles",
        "pct_calles_unico_carril", "densidad_cruces_km2",
        "intensidad_media", "intensidad_hora_punta", "carga_media",
        "ocupacion_media", "vmed_pond"
    ] if c in agg.columns]
    outcomes = ["pct_peatones", "severidad_por_mil", "tasa_peaton_1000_ano", "tasa_total_1000_ano"]
    correlaciones = {}
    for y in outcomes:
        correlaciones[y] = []
        for x in predictors:
            sub = agg.dropna(subset=[x, y])
            if len(sub) < 10: continue
            r, p = stats.pearsonr(sub[x], sub[y])
            correlaciones[y].append({
                "var": x,
                "r": float(round(r, 4)),
                "r2": float(round(r ** 2, 4)),  # Varianza explicada (coef. determinación)
                "p": float(p),
                "n": int(len(sub)),
                "sig": bool(p < 0.05),
            })

    gini_vals = {
        "pct_peatones":       float(round(gini(agg["pct_peatones"]), 4)),
        "severidad_por_mil":  float(round(gini(agg["severidad_por_mil"]), 4)),
        "tasa_peaton_1000":   float(round(gini(agg["tasa_peaton_1000_ano"]), 4)),
        "renta_persona":      float(round(gini(agg["renta_persona"]), 4)),
    }
    print(f"      Gini pct_peatones:   {gini_vals['pct_peatones']}")
    print(f"      Gini severidad:       {gini_vals['severidad_por_mil']}")
    print(f"      Gini renta/persona:   {gini_vals['renta_persona']}")

    # ------------------------------------------------------------
    # 7. Series temporales y categóricas (a nivel ciudad)
    # ------------------------------------------------------------
    print("\n[7/7] Series temporales y agregados categóricos…")
    evol_anual = acc.groupby("year").agg(
        n_total=("num_expediente", "count"),
        n_peatones=("tipo_persona", lambda s: (s == "Peatón").sum()),
        n_fallecidos=("gravedad_nivel", lambda s: (s == "Fallecido").sum()),
    ).reset_index()

    por_hora = acc.groupby("hour").agg(
        n_total=("num_expediente", "count"),
        n_peatones=("tipo_persona", lambda s: (s == "Peatón").sum()),
    ).reset_index()

    por_tipo = acc.groupby("tipo_accidente").size().rename("n").reset_index()
    por_vehiculo = acc.groupby("tipo_vehiculo").size().rename("n").reset_index().sort_values("n", ascending=False).head(15)
    por_gravedad = acc.groupby("gravedad_nivel").size().rename("n").reset_index()

    # ------------------------------------------------------------
    # 8. Persistir en DuckDB
    # ------------------------------------------------------------
    print("\n[8] Persistiendo en DuckDB…")
    if OUT_DB.exists(): OUT_DB.unlink()
    con = duckdb.connect(str(OUT_DB))

    # Tabla principal de barrios
    con.register("agg", agg)
    con.execute("CREATE TABLE barrios AS SELECT * FROM agg")
    con.execute("CREATE INDEX idx_b_cod ON barrios(cod_barrio)")
    con.execute("CREATE INDEX idx_b_dist ON barrios(cod_distrito)")

    # Tabla de accidentes (solo columnas relevantes; pesos más manejables)
    acc_slim = acc[[
        "num_expediente", "fecha", "year", "hour",
        "cod_distrito", "nom_distrito", "cod_barrio", "nom_barrio",
        "tipo_accidente", "tipo_vehiculo", "tipo_persona",
        "rango_edad", "sexo", "cod_lesividad", "gravedad_nivel",
        "lat", "lon", "positiva_alcohol",
    ]].copy()
    con.register("acc_slim", acc_slim)
    con.execute("CREATE TABLE accidentes AS SELECT * FROM acc_slim")
    con.execute("CREATE INDEX idx_a_barrio ON accidentes(cod_barrio)")
    con.execute("CREATE INDEX idx_a_year ON accidentes(year)")
    con.execute("CREATE INDEX idx_a_tipo ON accidentes(tipo_persona)")

    # Series temporales
    con.register("evol", evol_anual)
    con.execute("CREATE TABLE serie_anual AS SELECT * FROM evol")

    con.register("phora", por_hora)
    con.execute("CREATE TABLE serie_horaria AS SELECT * FROM phora")

    con.register("ptipo", por_tipo)
    con.execute("CREATE TABLE agr_tipo AS SELECT * FROM ptipo")

    con.register("pveh", por_vehiculo)
    con.execute("CREATE TABLE agr_vehiculo AS SELECT * FROM pveh")

    con.register("pgrav", por_gravedad)
    con.execute("CREATE TABLE agr_gravedad AS SELECT * FROM pgrav")

    con.close()
    print(f"      ✓ {OUT_DB.name} ({OUT_DB.stat().st_size/1024/1024:.1f} MB)")

    # ------------------------------------------------------------
    # 9. GeoJSON con valores embebidos (para Leaflet)
    # ------------------------------------------------------------
    print("\n[9] Generando GeoJSON con métricas embebidas…")
    agg_dict = agg.set_index("cod_barrio").to_dict("index")
    features_geo = []
    for _, row in gdf_wgs.iterrows():
        cod = int(str(row["COD_BAR"]).lstrip("0"))
        metrics = agg_dict.get(cod, {})
        # Limpiar NaN para JSON
        props = {
            "cod_barrio": cod,
            "nom_barrio": row["NOMBRE"],
            "cod_distrito": int(row["CODDIS"]),
            "nom_distrito": row["NOMDIS"],
        }
        for k in ["n_total", "n_peatones", "n_fallecidos", "n_graves",
                   "poblacion", "renta_persona", "renta_hogares", "tasa_paro",
                   "indice_vuln", "densidad_hab_ha", "pct_migrantes",
                   "pct_peatones", "severidad_por_mil",
                   "tasa_peaton_1000_ano", "tasa_total_1000_ano",
                   "rank_pct_peatones", "rank_severidad", "rank_tasa_peaton",
                   # Variables viarias y de tráfico
                   "ancho_medio_pond", "ancho_p50", "ancho_p90",
                   "pct_calle_estrecha", "pct_calle_amplia",
                   "n_carriles_pond", "pct_calles_3plus_carriles",
                   "n_cruces_semaforizados", "densidad_cruces_km2",
                   "intensidad_media", "intensidad_hora_punta",
                   "carga_media", "ocupacion_media", "vmed_pond"]:
            v = metrics.get(k)
            if v is None or (isinstance(v, float) and np.isnan(v)):
                props[k] = None
            else:
                props[k] = float(v) if isinstance(v, (np.floating, np.integer)) else v
        features_geo.append({
            "type": "Feature",
            "geometry": json.loads(gpd.GeoSeries([row["geometry"]]).to_json())["features"][0]["geometry"],
            "properties": props,
        })

    geojson = {"type": "FeatureCollection", "features": features_geo}
    with open(OUT_GEO, "w", encoding="utf-8") as f:
        json.dump(geojson, f, ensure_ascii=False, separators=(",", ":"))
    print(f"      ✓ {OUT_GEO.name} ({OUT_GEO.stat().st_size/1024/1024:.2f} MB)")

    # ------------------------------------------------------------
    # 10. Summary JSON para la portada
    # ------------------------------------------------------------
    print("\n[10] Generando summary.json para la portada…")

    # Ratio worst/best
    max_pct = float(agg["pct_peatones"].max())
    min_pct = float(agg["pct_peatones"].min())
    max_sev = float(agg["severidad_por_mil"].max())
    min_sev = float(agg["severidad_por_mil"].min())

    summary = {
        "metadata": {
            "generado": pd.Timestamp.now().isoformat(timespec="seconds"),
            "periodo": "2019-2025",
            "n_personas_implicadas": int(acc.shape[0]),
            "n_accidentes_unicos": int(acc["num_expediente"].nunique()),
            "n_peatones": int((acc["tipo_persona"] == "Peatón").sum()),
            "n_fallecidos": int((acc["gravedad_nivel"] == "Fallecido").sum()),
            "n_graves": int((acc["gravedad_nivel"] == "Grave").sum()),
            "n_barrios": int(len(agg)),
            "n_distritos": int(agg["cod_distrito"].nunique()),
            "porc_asignacion_spatial_join": 99.9,
        },
        "hallazgos_clave": {
            "ratio_pct_peatones_worst_best": round(max_pct / min_pct, 2),
            "pct_peatones_max": round(max_pct, 2),
            "pct_peatones_min": round(min_pct, 2),
            "ratio_severidad_worst_best": round(max_sev / min_sev, 2),
            "severidad_max": round(max_sev, 1),
            "severidad_min": round(min_sev, 1),
        },
        "correlaciones_principales": {
            "pct_peatones_vs_renta_hogares": next(c for c in correlaciones["pct_peatones"] if c["var"] == "renta_hogares"),
            "pct_peatones_vs_renta_persona": next(c for c in correlaciones["pct_peatones"] if c["var"] == "renta_persona"),
            "pct_peatones_vs_vulnerab":      next(c for c in correlaciones["pct_peatones"] if c["var"] == "indice_vuln"),
            "severidad_vs_renta_persona":    next(c for c in correlaciones["severidad_por_mil"] if c["var"] == "renta_persona"),
            "severidad_vs_vulnerab":         next(c for c in correlaciones["severidad_por_mil"] if c["var"] == "indice_vuln"),
        },
        "correlaciones_completas": correlaciones,
        "gini": gini_vals,
        "modelo_ols": ols_results,
        "modelo_rf": rf_results,
        "top10_pct_peatones": agg.nlargest(10, "pct_peatones")[
            ["cod_barrio", "nom_barrio", "nom_distrito", "pct_peatones",
             "renta_persona", "indice_vuln"]
        ].to_dict("records"),
        "top10_severidad": agg.nlargest(10, "severidad_por_mil")[
            ["cod_barrio", "nom_barrio", "nom_distrito", "severidad_por_mil",
             "renta_persona", "indice_vuln"]
        ].to_dict("records"),
        "evolucion_anual": evol_anual.to_dict("records"),
    }

    # Convertir np.* a Python nativo para JSON
    def to_python(obj):
        if isinstance(obj, dict): return {k: to_python(v) for k, v in obj.items()}
        if isinstance(obj, list): return [to_python(x) for x in obj]
        if isinstance(obj, (np.integer,)): return int(obj)
        if isinstance(obj, (np.floating,)):
            return None if np.isnan(obj) else float(obj)
        return obj
    summary = to_python(summary)

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"      ✓ {OUT_JSON.name} ({OUT_JSON.stat().st_size/1024:.1f} KB)")

    print("\n" + "=" * 72)
    print("BD y ficheros de la app construidos correctamente")
    print("=" * 72)
    print(f"\n  madrid_vertical.duckdb : {OUT_DB.stat().st_size/1024/1024:.1f} MB")
    print(f"  barrios.geojson        : {OUT_GEO.stat().st_size/1024/1024:.2f} MB")
    print(f"  summary.json           : {OUT_JSON.stat().st_size/1024:.1f} KB")
    print(f"\n  Hallazgos clave:")
    print(f"    Ratio pct peatones worst/best: {summary['hallazgos_clave']['ratio_pct_peatones_worst_best']}×")
    print(f"    Ratio severidad worst/best:    {summary['hallazgos_clave']['ratio_severidad_worst_best']}×")
    corr_rh = summary["correlaciones_principales"]["pct_peatones_vs_renta_hogares"]
    print(f"    Corr pct_peatones vs renta_hogares: r = {corr_rh['r']:+.3f}, p = {corr_rh['p']:.4g}")
    corr_sev = summary["correlaciones_principales"]["severidad_vs_renta_persona"]
    print(f"    Corr severidad vs renta_persona:    r = {corr_sev['r']:+.3f}, p = {corr_sev['p']:.4g}")


if __name__ == "__main__":
    main()
