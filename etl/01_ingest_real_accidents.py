"""
ETL 01 — Ingesta de datos REALES de accidentes de datos.madrid.es

Carga los CSV oficiales del portal, normaliza encoding y estructura,
y produce un único parquet con todos los accidentes 2019+ en
formato canónico.

Fuente oficial:
  https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle
  Estructura documentada (PDF Nov 2023): 19 columnas desde 2019.

Mapeo de lesividad (código -> nivel agregado) según documentación oficial:
  01 -> Leve  (Atención en urgencias sin ingreso)
  02 -> Leve  (Ingreso <= 24h)
  03 -> Grave (Ingreso > 24h)
  04 -> Fallecido (24h)
  05 -> Leve  (Asistencia ambulatoria)
  06 -> Leve  (Centro de salud)
  07 -> Leve  (Solo en el lugar)
  14 -> Sin asistencia
  77 -> Desconocido
  NaN / blanco -> Sin asistencia
"""

import os
import glob
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # raíz del repositorio
FUENTES = ROOT / "datos_reales"  # ficheros originales del Ayuntamiento (no van en git)
SRC_DIR  = FUENTES / "accidentes"
OUT_DIR  = ROOT / "data_real"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Mapeo oficial de lesividad según PDF Nov 2023
LESIVIDAD_MAP = {
    1: "Leve", 2: "Leve", 3: "Grave", 4: "Fallecido",
    5: "Leve", 6: "Leve", 7: "Leve",
    14: "Sin asistencia", 77: "Desconocido",
}

def normalizar_csv_2019plus(path: Path) -> pd.DataFrame | None:
    """Carga un CSV o XLSX con la estructura oficial post-2019 (19 columnas)."""
    # Excel o CSV
    if path.suffix.lower() in (".xlsx", ".xls"):
        try:
            df = pd.read_excel(path)
        except Exception as e:
            print(f"  ⚠ Error leyendo Excel: {e}")
            return None
    else:
        # El Ayto sirve UTF-8 pero algunas versiones salen en latin-1.
        # Probamos UTF-8-sig primero (tiene BOM) y si falla, latin-1.
        for enc in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                df = pd.read_csv(path, sep=";", encoding=enc, low_memory=False)
                if len(df.columns) >= 18:
                    break
            except UnicodeDecodeError:
                continue
        else:
            return None

    # Renombrar columna BOM-corrupta (empieza con ï»¿)
    rename = {}
    for c in df.columns:
        clean = c.strip().replace("\ufeff", "")
        if clean != c:
            rename[c] = clean
        # Normalizar 'estado_meteorolÃ³gico' -> 'estado_meteorologico'
        if "meteorol" in clean.lower():
            rename[c] = "estado_meteorologico"
    df = df.rename(columns=rename)

    # Verificar que es la estructura 2019+
    required = ["num_expediente", "fecha", "hora", "cod_distrito", "distrito",
                "tipo_accidente", "tipo_vehiculo", "tipo_persona",
                "cod_lesividad", "coordenada_x_utm", "coordenada_y_utm"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        print(f"  ⚠ Faltan columnas: {missing}")
        return None

    return df


def main():
    print("=" * 70)
    print("INGESTA DE ACCIDENTES REALES (datos.madrid.es)")
    print("=" * 70)

    csv_files = sorted(list(SRC_DIR.glob("*.csv")) + list(SRC_DIR.glob("*.xlsx")))
    dataframes = []

    for f in csv_files:
        if f.stat().st_size == 0:
            print(f"  ⊘ {f.name}: vacío")
            continue

        df = normalizar_csv_2019plus(f)
        if df is None:
            print(f"  ⊘ {f.name}: estructura antigua (pre-2019) — descartado")
            continue

        # Detectar año de los datos
        df["fecha_dt"] = pd.to_datetime(df["fecha"], format="%d/%m/%Y", errors="coerce")
        años = df["fecha_dt"].dt.year.value_counts().sort_index()
        año_str = ", ".join(f"{int(y)}:{int(n):,}" for y, n in años.items())

        print(f"  ✓ {f.name}")
        print(f"     Filas: {len(df):>6,}  Años: {año_str}")
        dataframes.append(df)

    if not dataframes:
        print("\n❌ No se encontraron CSV en formato 2019+")
        return

    print(f"\nConcatenando {len(dataframes)} CSV…")
    acc = pd.concat(dataframes, ignore_index=True)

    # Deduplicar (puede haber solapamiento entre ficheros "Año actual" y "Año vencido")
    before = len(acc)
    acc = acc.drop_duplicates(
        subset=["num_expediente", "tipo_persona", "cod_lesividad",
                "rango_edad", "sexo", "coordenada_x_utm", "coordenada_y_utm"],
        keep="first",
    )
    after = len(acc)
    print(f"  Duplicados eliminados: {before - after:,}")
    print(f"  Total registros únicos: {after:,}")

    # Normalizar lesividad
    acc["cod_lesividad"] = pd.to_numeric(acc["cod_lesividad"], errors="coerce")
    acc["gravedad_nivel"] = acc["cod_lesividad"].map(LESIVIDAD_MAP).fillna("Sin asistencia")

    # Tipos y limpieza
    acc["cod_distrito"] = pd.to_numeric(acc["cod_distrito"], errors="coerce").astype("Int64")
    acc["coordenada_x_utm"] = pd.to_numeric(acc["coordenada_x_utm"], errors="coerce")
    acc["coordenada_y_utm"] = pd.to_numeric(acc["coordenada_y_utm"], errors="coerce")
    acc["year"] = acc["fecha_dt"].dt.year.astype("Int64")
    acc["month"] = acc["fecha_dt"].dt.month.astype("Int64")
    acc["hour"] = pd.to_datetime(acc["hora"], format="%H:%M:%S", errors="coerce").dt.hour.astype("Int64")

    # Normalizar textos: quitar espacios y uniformar mayúsculas
    for col in ["distrito", "tipo_persona", "tipo_vehiculo", "tipo_accidente",
                "sexo", "rango_edad", "estado_meteorologico", "positiva_alcohol"]:
        if col in acc.columns:
            acc[col] = acc[col].astype(str).str.strip()
            acc[col] = acc[col].replace({"nan": pd.NA, "NULL": pd.NA, "": pd.NA})

    # Forzar fecha a string ISO y hora a string para evitar tipos mezclados
    acc["fecha"] = acc["fecha_dt"].dt.strftime("%Y-%m-%d")
    acc["hora"] = acc["hora"].astype(str).str.strip()

    # Forzar todas las columnas object a str (evita mezclas int/str entre CSV y Excel)
    for col in acc.select_dtypes(include="object").columns:
        acc[col] = acc[col].astype(str).replace({"nan": pd.NA, "<NA>": pd.NA})

    # Resumen descriptivo
    print("\n" + "=" * 70)
    print("RESUMEN DESCRIPTIVO — DATOS REALES")
    print("=" * 70)
    print(f"\n  Total registros (personas implicadas): {len(acc):>8,}")
    print(f"  Rango temporal: {acc['fecha_dt'].min().date()} → {acc['fecha_dt'].max().date()}")
    print(f"  Accidentes únicos (num_expediente): {acc['num_expediente'].nunique():>6,}")
    print(f"\n  Por año:")
    for y, n in acc["year"].value_counts().sort_index().items():
        exp_year = acc[acc['year']==y]['num_expediente'].nunique()
        print(f"    {int(y)}: {int(n):>7,} personas en {exp_year:>6,} accidentes")

    print(f"\n  Por tipo de persona:")
    for tipo, n in acc["tipo_persona"].value_counts().items():
        pct = 100 * n / len(acc)
        print(f"    {str(tipo):<15} {n:>7,}  ({pct:.1f}%)")

    print(f"\n  Por gravedad agregada:")
    for g, n in acc["gravedad_nivel"].value_counts().items():
        pct = 100 * n / len(acc)
        print(f"    {str(g):<20} {n:>7,}  ({pct:.1f}%)")

    print(f"\n  Peatones por año:")
    for y in sorted(acc["year"].dropna().unique()):
        p = acc[(acc["year"] == y) & (acc["tipo_persona"] == "Peatón")]
        print(f"    {int(y)}: {len(p):>5,} peatones implicados")

    print(f"\n  Fallecidos por año:")
    for y in sorted(acc["year"].dropna().unique()):
        p = acc[(acc["year"] == y) & (acc["gravedad_nivel"] == "Fallecido")]
        print(f"    {int(y)}: {len(p):>3} fallecidos")

    # Coordenadas UTM: comprobar que son válidas
    acc_utm = acc.dropna(subset=["coordenada_x_utm", "coordenada_y_utm"])
    print(f"\n  Registros con coordenadas UTM: {len(acc_utm):,} "
          f"({100*len(acc_utm)/len(acc):.1f}%)")
    print(f"    X UTM: {acc_utm['coordenada_x_utm'].min():.0f} – {acc_utm['coordenada_x_utm'].max():.0f}")
    print(f"    Y UTM: {acc_utm['coordenada_y_utm'].min():.0f} – {acc_utm['coordenada_y_utm'].max():.0f}")

    # Guardar
    out_path = OUT_DIR / "accidentes_real.parquet"
    acc.to_parquet(out_path, index=False, compression="snappy")
    out_path_csv = OUT_DIR / "accidentes_real_resumen.csv"
    # Versión CSV más ligera (solo columnas clave) para inspección
    acc[["num_expediente", "fecha", "year", "hour", "cod_distrito", "distrito",
         "tipo_accidente", "tipo_vehiculo", "tipo_persona", "gravedad_nivel",
         "coordenada_x_utm", "coordenada_y_utm", "positiva_alcohol"]
    ].to_csv(out_path_csv, index=False, encoding="utf-8")

    print(f"\n  ✓ Guardado: {out_path} ({out_path.stat().st_size/1024/1024:.1f} MB)")
    print(f"  ✓ Guardado: {out_path_csv} ({out_path_csv.stat().st_size/1024/1024:.1f} MB)")

    print("\n" + "=" * 70)
    print("AÑOS DISPONIBLES vs SOLICITADOS")
    print("=" * 70)
    años_disp = set(int(y) for y in acc["year"].dropna().unique())
    años_obj = {2019, 2020, 2021, 2022, 2023, 2024, 2025}
    print(f"  Disponibles: {sorted(años_disp)}")
    print(f"  Faltantes de 2019-2025: {sorted(años_obj - años_disp)}")


if __name__ == "__main__":
    main()
