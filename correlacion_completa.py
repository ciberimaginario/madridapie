"""Análisis completo con TODOS los indicadores: socio + viarios."""
import pandas as pd
import urllib.request
import json
from scipy import stats
import statsmodels.api as sm
from pathlib import Path

ROOT = Path(__file__).resolve().parent  # raíz del repositorio

print("[1/4] Cargando datos...")
with urllib.request.urlopen("http://127.0.0.1:5080/api/barrios") as r:
    df_barrios = pd.DataFrame(json.load(r)["barrios"])
df_ancho = pd.read_csv(str(ROOT / "data_extra/trafico/ancho_por_barrio.csv"))
df_trafico = pd.read_csv(str(ROOT / "data_extra/trafico/trafico_basico_por_barrio.csv"))
print(f"      {len(df_barrios)} barrios | ancho: {len(df_ancho)} | tráfico: {len(df_trafico)}")

print("\n[2/4] Merge...")
df = df_barrios.merge(df_ancho[["cod_barrio","ancho_medio_pond","ancho_p50",
                                 "pct_calle_estrecha","pct_calle_amplia"]],
                       on="cod_barrio", how="left")
df = df.merge(df_trafico[["cod_barrio","n_carriles_pond","pct_calles_3plus_carriles",
                           "pct_calles_unico_carril","n_carriles_max",
                           "n_cruces_semaforizados","densidad_cruces_km2",
                           "densidad_estaciones_km2","area_km2"]],
              on="cod_barrio", how="left")
print(f"      {len(df)} barrios merged")

print("\n[3/4] CORRELACIONES — todos los indicadores viarios")
print("="*82)
vars_trafico = ["ancho_medio_pond","pct_calle_amplia","n_carriles_pond",
                 "pct_calles_3plus_carriles","pct_calles_unico_carril",
                 "densidad_cruces_km2","densidad_estaciones_km2"]
outcomes = ["pct_peatones","severidad_por_mil","tasa_peaton_1000_ano","tasa_total_1000_ano"]

for y in outcomes:
    print(f"\n-> {y}")
    for x in vars_trafico:
        sub = df.dropna(subset=[x,y])
        if len(sub) < 10: continue
        r, p = stats.pearsonr(sub[x], sub[y])
        sig = "***" if p < 0.001 else ("**" if p < 0.01 else ("*" if p < 0.05 else "  "))
        print(f"    {x:<32} r = {r:+.3f}  p = {p:.4g}  {sig}  (n={len(sub)})")

print("\n[4/4] REGRESIÓN OLS — modelo COMPLETO socio + viarios")
print("="*82)
predictors_full = ["renta_persona","tasa_paro","indice_vuln","densidad_hab_ha",
                    "pct_migrantes","ancho_medio_pond","n_carriles_pond",
                    "densidad_cruces_km2"]

for outcome in ["pct_peatones","severidad_por_mil"]:
    cols = predictors_full + [outcome]
    sub = df.dropna(subset=cols).copy()
    if len(sub) < 30:
        print(f"\n{outcome}: datos insuficientes ({len(sub)})")
        continue
    print(f"\n-> {outcome} (n={len(sub)})")
    X = sub[predictors_full]
    X_std = (X - X.mean()) / X.std()
    X_std = sm.add_constant(X_std)
    y = sub[outcome]
    model = sm.OLS(y, X_std).fit()
    print(f"   R² = {model.rsquared:.3f}  R²adj = {model.rsquared_adj:.3f}  "
          f"F p = {model.f_pvalue:.4g}  AIC = {model.aic:.0f}")
    print(f"\n   Coeficientes (estandarizados, ordenados por |beta|):")
    coefs = pd.DataFrame({"var":model.params.index,"beta":model.params.values,"p":model.pvalues.values})
    coefs = coefs[coefs["var"]!="const"].copy()
    coefs["abs_beta"] = coefs["beta"].abs()
    coefs = coefs.sort_values("abs_beta", ascending=False)
    for _, r in coefs.iterrows():
        sig = "***" if r["p"] < 0.001 else ("**" if r["p"] < 0.01 else ("*" if r["p"] < 0.05 else "  "))
        sign = "+" if r["beta"] > 0 else "-"
        print(f"     {sign} {r['var']:<28} beta = {r['beta']:+.3f}  p = {r['p']:.4g}  {sig}")

print(f"\n{'='*82}")
print(f"REFERENCIA PREVIA (modelo solo socio):")
print(f"  pct_peatones:  R²adj = 0.27")
print(f"  severidad:     R²adj = 0.14")
