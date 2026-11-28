"""
ETL 04 — Enriquecimiento con datos viarios y de tráfico

Procesa los 4 datasets de tráfico y los agrega a nivel barrio:
  1. Ancho medio de viario (sigma.madrid.es / ArcGIS REST)
  2. Carriles por tramo viario (300723)
  3. Cruces semaforizados (300275)
  4. Histórico de tráfico (208627) — un mes representativo

Output: data_real/trafico_por_barrio.csv con 18 nuevas variables por barrio.
"""

import pandas as pd
import geopandas as gpd
import numpy as np
import xml.etree.ElementTree as ET
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent  # raíz del repositorio
FUENTES = ROOT / "datos_reales"  # ficheros originales del Ayuntamiento (no van en git)
TRAFICO = FUENTES / "trafico"
BARRIOS_SHP = str(FUENTES / "barrios" / "BARRIOS.shp")

OUT = ROOT / "data_real" / "trafico_por_barrio.csv"
OUT.parent.mkdir(parents=True, exist_ok=True)


def weighted_quantile(values, weights, q):
    df = pd.DataFrame({"v": values, "w": weights}).sort_values("v")
    cum = df["w"].cumsum() / df["w"].sum()
    return float(np.interp(q, cum, df["v"]))


def main():
    print("=" * 78)
    print("ETL 04 — Enriquecimiento con datos viarios")
    print("=" * 78)

    # ============================================================
    # BARRIOS (referencia)
    # ============================================================
    print("\n[0] Cargando barrios oficiales...")
    gdf_barrios = gpd.read_file(BARRIOS_SHP)
    gdf_barrios["cod_barrio"] = gdf_barrios["COD_BAR"].astype(str).str.lstrip("0").astype(int)
    gdf_barrios["area_km2"] = gdf_barrios.geometry.area / 1e6
    print(f"      {len(gdf_barrios)} barrios | CRS: {gdf_barrios.crs}")

    # ============================================================
    # 1. ANCHO DE VIARIO
    # ============================================================
    print("\n[1/4] ANCHO DE VIARIO (sigma.madrid.es)")
    print("      Cargando ancho_viario.geojson...")
    gdf_ancho = gpd.read_file(TRAFICO / "ancho_viario.geojson")

    # Reproyectar a 25830 (el GeoJSON viene en 4326)
    if gdf_ancho.crs.to_epsg() != 25830:
        gdf_ancho = gdf_ancho.to_crs("EPSG:25830")
    gdf_ancho = gdf_ancho[gdf_ancho["Ancho_medio"] > 0].copy()
    gdf_ancho["area_m2"] = gdf_ancho.geometry.area
    print(f"      {len(gdf_ancho):,} tramos válidos | área total: {gdf_ancho['area_m2'].sum()/1e6:.1f} km²")

    # Spatial join por centroide
    gdf_ancho_pts = gdf_ancho.copy()
    gdf_ancho_pts["geometry"] = gdf_ancho.geometry.centroid
    j_ancho = gpd.sjoin(
        gdf_ancho_pts[["Ancho_medio", "area_m2", "geometry"]],
        gdf_barrios[["cod_barrio", "geometry"]],
        how="left", predicate="within"
    )
    j_ancho = j_ancho.dropna(subset=["cod_barrio"])

    # Agregación ponderada por área
    rows_ancho = []
    for cod, g in j_ancho.groupby("cod_barrio"):
        ancho_pond = (g["Ancho_medio"] * g["area_m2"]).sum() / g["area_m2"].sum()
        p50 = weighted_quantile(g["Ancho_medio"], g["area_m2"], 0.50)
        p90 = weighted_quantile(g["Ancho_medio"], g["area_m2"], 0.90)
        pct_estrecha = g.loc[g["Ancho_medio"] < 6, "area_m2"].sum() / g["area_m2"].sum() * 100
        pct_amplia = g.loc[g["Ancho_medio"] >= 12, "area_m2"].sum() / g["area_m2"].sum() * 100
        rows_ancho.append({
            "cod_barrio": int(cod),
            "ancho_medio_pond": round(ancho_pond, 2),
            "ancho_p50": round(p50, 2),
            "ancho_p90": round(p90, 2),
            "pct_calle_estrecha": round(pct_estrecha, 1),
            "pct_calle_amplia": round(pct_amplia, 1),
        })
    df_ancho = pd.DataFrame(rows_ancho)
    print(f"      ✓ {len(df_ancho)} barrios con datos de ancho")

    # ============================================================
    # 2. CARRILES POR TRAMO
    # ============================================================
    print("\n[2/4] CARRILES POR TRAMO (300723)")
    gdf_carr = gpd.read_file(TRAFICO / "numero_carriles_calle.shp")
    gdf_carr_pts = gdf_carr.copy()
    gdf_carr_pts["geometry"] = gdf_carr.geometry.centroid
    j_carr = gpd.sjoin(
        gdf_carr_pts[["N_CARRILES", "Longitud", "geometry"]],
        gdf_barrios[["cod_barrio", "geometry"]],
        how="left", predicate="within"
    )
    j_carr = j_carr.dropna(subset=["cod_barrio"])
    rows_carr = []
    for cod, g in j_carr.groupby("cod_barrio"):
        pond = (g["N_CARRILES"] * g["Longitud"]).sum() / g["Longitud"].sum()
        pct_3plus = g.loc[g["N_CARRILES"] >= 3, "Longitud"].sum() / g["Longitud"].sum() * 100
        pct_unico = g.loc[g["N_CARRILES"] == 1, "Longitud"].sum() / g["Longitud"].sum() * 100
        rows_carr.append({
            "cod_barrio": int(cod),
            "n_carriles_pond": round(pond, 2),
            "pct_calles_3plus_carriles": round(pct_3plus, 1),
            "pct_calles_unico_carril": round(pct_unico, 1),
            "n_carriles_max": int(g["N_CARRILES"].max()),
        })
    df_carr = pd.DataFrame(rows_carr)
    print(f"      ✓ {len(df_carr)} barrios con datos de carriles")

    # ============================================================
    # 3. CRUCES SEMAFORIZADOS
    # ============================================================
    print("\n[3/4] CRUCES SEMAFORIZADOS (300275)")
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "geo": "http://www.w3.org/2003/01/geo/wgs84_pos#",
    }
    tree = ET.parse(TRAFICO / "300275-4-cruces-semaforizados-geo.geo")
    cruces = []
    for entry in tree.getroot().findall("atom:entry", ns):
        try:
            t = entry.find("atom:title", ns).text
            la = float(entry.find("geo:lat", ns).text)
            lo = float(entry.find("geo:long", ns).text)
            cruces.append({"nombre": t, "lat": la, "lon": lo})
        except (AttributeError, ValueError):
            continue
    print(f"      {len(cruces):,} cruces leídos del XML")

    df_cruces = pd.DataFrame(cruces)
    gdf_cruces = gpd.GeoDataFrame(
        df_cruces,
        geometry=gpd.points_from_xy(df_cruces["lon"], df_cruces["lat"]),
        crs="EPSG:4326",
    ).to_crs("EPSG:25830")
    j_cruces = gpd.sjoin(
        gdf_cruces[["geometry"]],
        gdf_barrios[["cod_barrio", "geometry"]],
        how="left", predicate="within",
    ).dropna(subset=["cod_barrio"])
    df_cr = (j_cruces.groupby("cod_barrio").size()
             .reset_index(name="n_cruces_semaforizados"))
    df_cr["cod_barrio"] = df_cr["cod_barrio"].astype(int)
    print(f"      ✓ {len(df_cr)} barrios con cruces semaforizados")

    # ============================================================
    # 4. HISTÓRICO DE TRÁFICO (1 mes)
    # ============================================================
    print("\n[4/4] HISTÓRICO DE TRÁFICO (febrero 2026, 12M filas)")
    print("      Cargando CSV de 679 MB...")
    df_trf = pd.read_csv(TRAFICO / "02-2026.csv", sep=";", low_memory=False)

    # Filtrar errores y medidas estándar
    df_trf = df_trf[(df_trf["error"] == "N") &
                    (df_trf["periodo_integracion"] == 15)].copy()
    df_trf["vmed_num"] = pd.to_numeric(df_trf["vmed"], errors="coerce")
    df_trf["fecha_dt"] = pd.to_datetime(df_trf["fecha"])
    df_trf["hora"] = df_trf["fecha_dt"].dt.hour
    df_trf["laborable"] = df_trf["fecha_dt"].dt.dayofweek < 5
    df_lab = df_trf[df_trf["laborable"]].copy()
    df_lab["hora_punta"] = df_lab["hora"].between(7, 10) | df_lab["hora"].between(17, 20)
    print(f"      Filas válidas en laborables: {len(df_lab):,}")

    # Agregar por estación
    agg_st = df_lab.groupby("id").agg(
        intensidad_media=("intensidad", "mean"),
        carga_media=("carga", "mean"),
        ocupacion_media=("ocupacion", "mean"),
        vmed_media=("vmed_num", lambda s: s[s > 0].mean() if (s > 0).any() else np.nan),
    ).reset_index()
    int_punta = (df_lab[df_lab["hora_punta"]]
                 .groupby("id")["intensidad"].mean()
                 .reset_index().rename(columns={"intensidad": "intensidad_hora_punta"}))
    int_valle = (df_lab[~df_lab["hora_punta"]]
                 .groupby("id")["intensidad"].mean()
                 .reset_index().rename(columns={"intensidad": "intensidad_valle"}))
    agg_st = agg_st.merge(int_punta, on="id", how="left").merge(int_valle, on="id", how="left")
    agg_st["ratio_punta_valle"] = agg_st["intensidad_hora_punta"] / agg_st["intensidad_valle"]
    print(f"      {len(agg_st):,} estaciones agregadas | con velocidad: {agg_st['vmed_media'].notna().sum()}")

    # Cruzar con ubicación
    gdf_pmed = gpd.read_file(TRAFICO / "pmed_ubicacion_03-2026.shp")
    gdf_st = gdf_pmed.merge(agg_st, left_on="ID", right_on="id", how="inner")
    j_st = gpd.sjoin(
        gdf_st[["intensidad_media", "carga_media", "ocupacion_media",
                "vmed_media", "intensidad_hora_punta", "ratio_punta_valle",
                "geometry"]],
        gdf_barrios[["cod_barrio", "geometry"]],
        how="left", predicate="within",
    ).dropna(subset=["cod_barrio"])

    rows_trf = []
    for cod, g in j_st.groupby("cod_barrio"):
        rows_trf.append({
            "cod_barrio": int(cod),
            "n_estaciones_trf": len(g),
            "intensidad_media": round(g["intensidad_media"].mean(), 1),
            "intensidad_hora_punta": round(g["intensidad_hora_punta"].mean(), 1),
            "carga_media": round(g["carga_media"].mean(), 2),
            "ocupacion_media": round(g["ocupacion_media"].mean(), 2),
            "ratio_punta_valle": round(g["ratio_punta_valle"].mean(), 2)
                if pd.notna(g["ratio_punta_valle"].mean()) else None,
            "n_estaciones_velocidad": int(g["vmed_media"].notna().sum()),
            "vmed_pond": round(
                (g["vmed_media"].dropna() * g.loc[g["vmed_media"].notna(), "intensidad_media"]).sum()
                / g.loc[g["vmed_media"].notna(), "intensidad_media"].sum(), 1
            ) if g["vmed_media"].notna().any() else None,
        })
    df_trf_agg = pd.DataFrame(rows_trf)
    print(f"      ✓ {len(df_trf_agg)} barrios con datos de tráfico horario")

    # ============================================================
    # FUSIÓN FINAL
    # ============================================================
    print("\n[5] Fusión final…")
    df_full = gdf_barrios[["cod_barrio", "NOMBRE", "area_km2"]].rename(
        columns={"NOMBRE": "nom_barrio"}
    )
    for d in (df_ancho, df_carr, df_cr, df_trf_agg):
        df_full = df_full.merge(d, on="cod_barrio", how="left")

    # Densidades
    df_full["n_cruces_semaforizados"] = df_full["n_cruces_semaforizados"].fillna(0).astype(int)
    df_full["densidad_cruces_km2"] = (df_full["n_cruces_semaforizados"] / df_full["area_km2"]).round(2)

    df_full = df_full.sort_values("cod_barrio")
    df_full.to_csv(OUT, index=False, encoding="utf-8")

    print(f"\n✓ {OUT.name} guardado ({len(df_full)} barrios × {len(df_full.columns)} columnas)")
    print(f"\nVariables nuevas disponibles:")
    print(f"  - Ancho viario:   ancho_medio_pond, ancho_p50, ancho_p90, pct_calle_estrecha, pct_calle_amplia")
    print(f"  - Carriles:       n_carriles_pond, pct_calles_3plus_carriles, pct_calles_unico_carril, n_carriles_max")
    print(f"  - Cruces:         n_cruces_semaforizados, densidad_cruces_km2")
    print(f"  - Tráfico:        intensidad_media, intensidad_hora_punta, carga_media,")
    print(f"                    ocupacion_media, ratio_punta_valle, vmed_pond")


if __name__ == "__main__":
    main()
