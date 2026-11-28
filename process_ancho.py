"""Calcula ancho medio ponderado de viario por barrio (CRS-corregido)."""
import pandas as pd
import geopandas as gpd
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parent  # raíz del repositorio

print("[1/5] Cargando ancho_viario.geojson (127 MB)...")
gdf_viario = gpd.read_file(str(ROOT / "data_extra/trafico/ancho_viario.geojson"))
print(f"      CRS original: {gdf_viario.crs}")

# REPROYECTAR a EPSG:25830 (UTM ETRS89 zona 30N) para cálculos métricos
print("      Reproyectando a EPSG:25830...")
gdf_viario = gdf_viario.to_crs("EPSG:25830")

gdf_viario = gdf_viario[gdf_viario["Ancho_medio"] > 0].copy()
print(f"      {len(gdf_viario):,} tramos con ancho válido")

gdf_viario["area_m2"] = gdf_viario.geometry.area
print(f"      Área total viaria: {gdf_viario['area_m2'].sum()/1e6:.1f} km²")

print("\n[2/5] Cargando barrios oficiales...")
gdf_barrios = gpd.read_file(str(ROOT / "app/static/data/barrios.geojson"))
if gdf_barrios.crs.to_epsg() == 4326:
    gdf_barrios = gdf_barrios.to_crs("EPSG:25830")
print(f"      {len(gdf_barrios)} barrios | CRS: {gdf_barrios.crs}")

print("\n[3/5] Calculando centroide de cada tramo...")
gdf_centroids = gdf_viario.copy()
gdf_centroids["geometry"] = gdf_centroids.geometry.centroid

print("\n[4/5] Spatial join: tramos → barrios...")
joined = gpd.sjoin(
    gdf_centroids[["Ancho_medio", "area_m2", "VIAS", "geometry"]],
    gdf_barrios[["cod_barrio", "nom_barrio", "geometry"]],
    how="left", predicate="within"
)
asignados = joined["cod_barrio"].notna().sum()
print(f"      {asignados:,} / {len(joined):,} tramos asignados ({100*asignados/len(joined):.1f}%)")

print("\n[5/5] Agregando por barrio (media ponderada por área)...")
joined_ok = joined.dropna(subset=["cod_barrio"])

def weighted_quantile(series, weights, q):
    s = pd.DataFrame({"v": series, "w": weights}).sort_values("v")
    cum = s["w"].cumsum() / s["w"].sum()
    return np.interp(q, cum, s["v"])

resultados = []
for cod, grupo in joined_ok.groupby("cod_barrio"):
    ancho_pond = (grupo["Ancho_medio"] * grupo["area_m2"]).sum() / grupo["area_m2"].sum()
    p50 = weighted_quantile(grupo["Ancho_medio"], grupo["area_m2"], 0.50)
    p90 = weighted_quantile(grupo["Ancho_medio"], grupo["area_m2"], 0.90)
    pct_est = (grupo[grupo["Ancho_medio"] < 6]["area_m2"].sum() / grupo["area_m2"].sum() * 100)
    pct_amp = (grupo[grupo["Ancho_medio"] >= 12]["area_m2"].sum() / grupo["area_m2"].sum() * 100)
    resultados.append({
        "cod_barrio": int(cod),
        "nom_barrio": grupo["nom_barrio"].iloc[0],
        "n_tramos": len(grupo),
        "ancho_medio_pond": round(ancho_pond, 2),
        "ancho_p50": round(p50, 2),
        "ancho_p90": round(p90, 2),
        "pct_calle_estrecha": round(pct_est, 1),
        "pct_calle_amplia": round(pct_amp, 1),
    })

df_out = pd.DataFrame(resultados).sort_values("ancho_medio_pond", ascending=False)
df_out.to_csv(str(ROOT / "data_extra/trafico/ancho_por_barrio.csv"), index=False, encoding="utf-8")

print(f"\n✓ Generado: data_extra/trafico/ancho_por_barrio.csv ({len(df_out)} barrios)")
print("\n=== TOP 10 barrios con CALLES MÁS ANCHAS ===")
print(df_out.head(10)[["nom_barrio", "ancho_medio_pond", "pct_calle_amplia"]].to_string(index=False))
print("\n=== TOP 10 barrios con CALLES MÁS ESTRECHAS ===")
print(df_out.tail(10).iloc[::-1][["nom_barrio", "ancho_medio_pond", "pct_calle_estrecha"]].to_string(index=False))
