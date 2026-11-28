"""Cruza ancho de viario con siniestralidad y calcula correlaciones."""
import pandas as pd
import urllib.request
import json
from scipy import stats
from pathlib import Path

ROOT = Path(__file__).resolve().parent  # raíz del repositorio

print("[1/3] Cargando datos...")
df_ancho = pd.read_csv(str(ROOT / "data_extra/trafico/ancho_por_barrio.csv"))
print(f"      Ancho: {len(df_ancho)} barrios")

print("[2/3] Descargando datos de barrios desde la API...")
with urllib.request.urlopen("http://127.0.0.1:5080/api/barrios") as r:
    data = json.load(r)
df_barrios = pd.DataFrame(data["barrios"])
print(f"      Barrios API: {len(df_barrios)}")

df = df_barrios.merge(
    df_ancho[["cod_barrio", "ancho_medio_pond", "ancho_p50",
              "pct_calle_estrecha", "pct_calle_amplia"]],
    on="cod_barrio", how="left"
)
print(f"      Merge: {len(df)} barrios")

print("\n[3/3] CORRELACIONES — siniestralidad x ancho de calle")
print("="*78)

vars_ancho = ["ancho_medio_pond", "ancho_p50", "pct_calle_amplia", "pct_calle_estrecha"]
outcomes = ["pct_peatones", "severidad_por_mil", "tasa_peaton_1000_ano", "tasa_total_1000_ano"]

for y in outcomes:
    print(f"\n-> {y}")
    for x in vars_ancho:
        sub = df.dropna(subset=[x, y])
        if len(sub) < 10:
            continue
        r, p = stats.pearsonr(sub[x], sub[y])
        sig = "***" if p < 0.001 else ("**" if p < 0.01 else ("*" if p < 0.05 else "  "))
        print(f"    {x:<22} r = {r:+.3f}  p = {p:.4g}  {sig}  (n={len(sub)})")

print("\n" + "="*78)
print("CORRELACIONES: ancho de calle x renta y vulnerabilidad")
print("="*78)
for x in vars_ancho:
    for y in ["renta_persona", "renta_hogares", "tasa_paro", "indice_vuln"]:
        sub = df.dropna(subset=[x, y])
        if len(sub) < 10:
            continue
        r, p = stats.pearsonr(sub[x], sub[y])
        sig = "***" if p < 0.001 else ("**" if p < 0.01 else ("*" if p < 0.05 else "  "))
        print(f"  {x:<22} x {y:<18}  r = {r:+.3f}  p = {p:.4g}  {sig}")

print("\n" + "="*78)
print("CASOS EXTREMOS - calles ANCHAS y mucha severidad")
print("="*78)
df_sorted = df.dropna(subset=["ancho_medio_pond", "severidad_por_mil"])
top = df_sorted.sort_values(["ancho_medio_pond", "severidad_por_mil"], ascending=[False, False]).head(10)
print(top[["nom_barrio", "nom_distrito", "ancho_medio_pond",
           "severidad_por_mil", "renta_persona"]].to_string(index=False))

print("\n=== Calles ESTRECHAS y mucho % peatones ===")
top2 = df_sorted.sort_values(["ancho_medio_pond", "pct_peatones"], ascending=[True, False]).head(10)
print(top2[["nom_barrio", "nom_distrito", "ancho_medio_pond",
            "pct_peatones", "renta_persona"]].to_string(index=False))
