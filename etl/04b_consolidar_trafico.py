"""
ETL 04b — Consolidación de datos viarios (cuando los CSVs ya están procesados)

Carga los 3 CSVs intermedios (ancho_por_barrio, trafico_basico, trafico_horario)
y los une en un único trafico_por_barrio.csv listo para integrarse en la BD.

Si falta alguno, usa NaN — el ETL principal trabaja con datos parciales también.
"""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # raíz del repositorio
DATA_TRAFICO = ROOT / "data_extra" / "trafico"  # CSV intermedios incluidos en el repositorio
OUT = ROOT / "data_real" / "trafico_por_barrio.csv"


def main():
    print("="*70)
    print("ETL 04b — Consolidación de datos viarios")
    print("="*70)

    # Base: 131 barrios desde la BD existente
    df_base = pd.read_csv(ROOT / "data_real" / "barrios_real_final.csv")
    df = df_base[["cod_barrio", "nom_barrio"]].copy()
    print(f"\nBase: {len(df)} barrios")

    # 1. Ancho de viario
    p_ancho = DATA_TRAFICO / "ancho_por_barrio.csv"
    if p_ancho.exists():
        df_ancho = pd.read_csv(p_ancho)
        df = df.merge(df_ancho[["cod_barrio", "ancho_medio_pond", "ancho_p50",
                                  "ancho_p90", "pct_calle_estrecha", "pct_calle_amplia"]],
                       on="cod_barrio", how="left")
        print(f"  ✓ Ancho viario: {df['ancho_medio_pond'].notna().sum()} barrios")
    else:
        print(f"  ⚠ Falta {p_ancho.name} — datos de ancho no disponibles")
        for col in ["ancho_medio_pond", "ancho_p50", "ancho_p90",
                    "pct_calle_estrecha", "pct_calle_amplia"]:
            df[col] = None

    # 2. Tráfico básico (carriles, cruces, estaciones)
    p_basico = DATA_TRAFICO / "trafico_basico_por_barrio.csv"
    if p_basico.exists():
        df_basico = pd.read_csv(p_basico)
        df = df.merge(df_basico[["cod_barrio", "area_km2",
                                   "n_carriles_pond", "pct_calles_3plus_carriles",
                                   "pct_calles_unico_carril", "n_carriles_max",
                                   "n_cruces_semaforizados", "densidad_cruces_km2",
                                   "n_estaciones_trafico", "densidad_estaciones_km2"]],
                       on="cod_barrio", how="left")
        print(f"  ✓ Tráfico básico: {df['n_carriles_pond'].notna().sum()} barrios")

    # 3. Tráfico horario (intensidad, velocidad)
    p_horario = DATA_TRAFICO / "trafico_horario_por_barrio.csv"
    if p_horario.exists():
        df_horario = pd.read_csv(p_horario)
        df = df.merge(df_horario[["cod_barrio", "intensidad_media", "intensidad_hora_punta",
                                    "carga_media", "ocupacion_media", "ratio_punta_valle",
                                    "vmed_pond", "n_estaciones_velocidad"]],
                       on="cod_barrio", how="left")
        print(f"  ✓ Tráfico horario: {df['intensidad_media'].notna().sum()} barrios")
        print(f"    Velocidad: {df['vmed_pond'].notna().sum()} barrios")

    # Guardar
    df.to_csv(OUT, index=False, encoding="utf-8")
    print(f"\n✓ {OUT.name} guardado: {len(df)} barrios × {len(df.columns)} columnas")

    print(f"\nResumen de cobertura:")
    new_cols = [c for c in df.columns if c not in ("cod_barrio", "nom_barrio")]
    for c in new_cols:
        n = df[c].notna().sum()
        print(f"  {c:<32}  {n:>3}/131  ({100*n/131:.0f}%)")


if __name__ == "__main__":
    main()
