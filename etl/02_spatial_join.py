"""
ETL 02 — Asignación espacial de accidentes a barrios oficiales.

Realiza un spatial join entre las coordenadas UTM ETRS89/30N de los accidentes
(dataset oficial 300228) y los polígonos oficiales de los 131 barrios del
Nomenclátor municipal (dataset 300496, v3.4.1).

Ambos datasets usan el mismo CRS (EPSG:25830), por lo que el join es directo
sin reproyecciones.

Input:
  - data_real/accidentes_real.parquet  (generado por 01_ingest_real_accidents.py)
  - datos_reales/barrios/BARRIOS.shp

Output:
  - data_real/accidentes_con_barrio.parquet  (con columnas COD_BAR, NOMBRE, CODDIS, NOMDIS)

Tasa de asignación esperada: ~99,9% (169 registros fuera de Madrid se descartan).
"""
from pathlib import Path
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point

ROOT = Path(__file__).resolve().parent.parent  # raíz del repositorio
FUENTES = ROOT / "datos_reales"  # ficheros originales del Ayuntamiento (no van en git)
DATA = ROOT / "data_real"
SHP  = str(FUENTES / "barrios" / "BARRIOS.shp")


def main():
    print("=" * 72)
    print("ETL 02 — Spatial join accidentes → barrios")
    print("=" * 72)

    print("\n[1/3] Cargando shapefile…")
    barrios = gpd.read_file(SHP)
    print(f"      CRS: {barrios.crs}  ·  Features: {len(barrios)}")

    print("\n[2/3] Cargando accidentes y construyendo geometrías UTM…")
    acc = pd.read_parquet(DATA / "accidentes_real.parquet")
    acc_valid = acc.dropna(subset=["coordenada_x_utm", "coordenada_y_utm"]).copy()
    acc_valid["geometry"] = [
        Point(xy) for xy in zip(acc_valid["coordenada_x_utm"],
                                  acc_valid["coordenada_y_utm"])
    ]
    acc_gdf = gpd.GeoDataFrame(acc_valid, geometry="geometry", crs="EPSG:25830")
    print(f"      {len(acc_gdf):,} registros con coordenadas válidas")

    print("\n[3/3] Ejecutando spatial join (punto dentro de polígono)…")
    joined = gpd.sjoin(
        acc_gdf,
        barrios[["COD_BAR", "NOMBRE", "CODDIS", "NOMDIS", "geometry"]],
        how="left", predicate="within",
    )
    asignados = joined["COD_BAR"].notna().sum()
    no_asignados = joined["COD_BAR"].isna().sum()
    pct = 100 * asignados / len(joined)

    print(f"      Asignados: {asignados:,}")
    print(f"      Fuera de Madrid: {no_asignados:,}")
    print(f"      Tasa de éxito: {pct:.2f}%")

    # Guardar (dropeando geometry y el index_right del join)
    out = joined.drop(columns=["geometry", "index_right"]).copy()
    out_path = DATA / "accidentes_con_barrio.parquet"
    out.to_parquet(out_path, index=False, compression="snappy")
    print(f"\n✓ Guardado: {out_path} ({out_path.stat().st_size/1024/1024:.1f} MB)")


if __name__ == "__main__":
    main()
