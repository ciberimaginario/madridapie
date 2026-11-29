"""
Generador de informes PDF individuales por barrio.
Usa ReportLab (sin dependencias de sistema, más ligero que weasyprint).
"""
import io
from datetime import date
from flask import Blueprint, send_file, abort
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, HRFlowable, PageBreak)

from ..db import query_one, query_all

reports_bp = Blueprint("reports", __name__)

# Colores Ciberimaginario
C_PRIMARY   = colors.HexColor("#8f1000")
C_DARK      = colors.HexColor("#333333")
C_SECOND    = colors.HexColor("#666666")
C_LIGHT_BG  = colors.HexColor("#eeeeee")


def _pdf_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("MVTitle",
        fontName="Helvetica-Bold", fontSize=20, textColor=C_PRIMARY,
        spaceAfter=6, leading=24))
    styles.add(ParagraphStyle("MVSub",
        fontName="Helvetica", fontSize=11, textColor=C_SECOND,
        spaceAfter=12))
    styles.add(ParagraphStyle("MVH2",
        fontName="Helvetica-Bold", fontSize=12, textColor=C_PRIMARY,
        spaceBefore=14, spaceAfter=6))
    styles.add(ParagraphStyle("MVBody",
        fontName="Helvetica", fontSize=10, textColor=C_DARK,
        spaceAfter=6, alignment=TA_JUSTIFY, leading=13))
    styles.add(ParagraphStyle("MVSmall",
        fontName="Helvetica", fontSize=8, textColor=C_SECOND,
        alignment=TA_LEFT))
    return styles


def _fmt_num(n):
    if n is None: return "—"
    if isinstance(n, (int,)): return f"{n:,}".replace(",", ".")
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_pct(n, decimals=2):
    if n is None: return "—"
    return f"{n:.{decimals}f}%".replace(".", ",")


def _fmt_eur(n):
    if n is None: return "—"
    return f"{n:,.0f} €".replace(",", ".")


@reports_bp.route("/barrio/<int:cod_barrio>/informe.pdf")
def informe_barrio(cod_barrio):
    """Genera un PDF 2-3 páginas con todo el análisis del barrio."""
    b = query_one("SELECT * FROM barrios WHERE cod_barrio = ?", [cod_barrio])
    if not b:
        abort(404)

    evol = query_all("""
        SELECT year, COUNT(*) as n_total,
               COUNT(*) FILTER (WHERE tipo_persona='Peatón') as n_peatones,
               COUNT(*) FILTER (WHERE gravedad_nivel='Fallecido') as n_fallecidos,
               COUNT(*) FILTER (WHERE gravedad_nivel='Grave') as n_graves
        FROM accidentes WHERE cod_barrio = ? GROUP BY year ORDER BY year
    """, [cod_barrio])

    por_tipo = query_all("""
        SELECT tipo_accidente, COUNT(*) as n
        FROM accidentes WHERE cod_barrio = ?
        GROUP BY tipo_accidente ORDER BY n DESC LIMIT 6
    """, [cod_barrio])

    # Construcción PDF
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                             leftMargin=2*cm, rightMargin=2*cm,
                             topMargin=1.5*cm, bottomMargin=2*cm)
    styles = _pdf_styles()
    story = []

    # Cabecera
    story.append(Paragraph("MADRID A PIE", ParagraphStyle(
        "h", fontName="Helvetica-Bold", fontSize=10, textColor=C_PRIMARY,
        spaceAfter=0)))
    story.append(Paragraph("Desigualdad en la siniestralidad peatonal",
        ParagraphStyle("hs", fontName="Helvetica", fontSize=9,
                         textColor=C_SECOND, spaceAfter=12)))
    story.append(HRFlowable(width="100%", thickness=1, color=C_PRIMARY,
                              spaceBefore=0, spaceAfter=14))

    # Título del barrio
    story.append(Paragraph(b["nom_barrio"], styles["MVTitle"]))
    story.append(Paragraph(
        f"Distrito de {b['nom_distrito']} · Código {b['cod_barrio']:03d} · "
        f"Periodo 2019-2025",
        styles["MVSub"]))

    # Métricas clave
    story.append(Paragraph("MÉTRICAS DE SINIESTRALIDAD", styles["MVH2"]))

    metric_data = [
        ["Indicador", "Valor del barrio", "Ranking (de 131)"],
        ["% peatones sobre total accidentes",
         _fmt_pct(b["pct_peatones"]),
         f"#{b['rank_pct_peatones']}"],
        ["Tasa peatones atropellados / 1.000 hab / año",
         _fmt_num(b["tasa_peaton_1000_ano"]),
         f"#{b['rank_tasa_peaton']}"],
        ["Severidad por mil siniestros (graves + fallecidos)",
         _fmt_num(b["severidad_por_mil"]) + "‰",
         f"#{b['rank_severidad']}"],
        ["Total personas implicadas", _fmt_num(int(b["n_total"])), ""],
        ["Peatones atropellados", _fmt_num(int(b["n_peatones"])), ""],
        ["Fallecidos", _fmt_num(int(b["n_fallecidos"])), ""],
        ["Heridos graves", _fmt_num(int(b["n_graves"])), ""],
    ]
    t = Table(metric_data, colWidths=[9*cm, 4.5*cm, 3.5*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), C_PRIMARY),
        ("TEXTCOLOR",  (0,0), (-1,0), colors.white),
        ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE",   (0,0), (-1,0), 9),
        ("FONTSIZE",   (0,1), (-1,-1), 9),
        ("GRID",       (0,0), (-1,-1), 0.25, colors.lightgrey),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, C_LIGHT_BG]),
        ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
        ("ALIGN",      (1,0), (-1,-1), "CENTER"),
        ("LEFTPADDING",(0,0), (-1,-1), 6),
        ("RIGHTPADDING",(0,0),(-1,-1), 6),
        ("TOPPADDING", (0,0), (-1,-1), 5),
        ("BOTTOMPADDING",(0,0),(-1,-1), 5),
    ]))
    story.append(t)

    # Indicadores socioeconómicos
    story.append(Paragraph("CONTEXTO SOCIOECONÓMICO", styles["MVH2"]))
    econ_data = [
        ["Variable", "Valor"],
        ["Población", _fmt_num(int(b["poblacion"]))],
        ["Densidad", f"{_fmt_num(b['densidad_hab_ha'])} hab/ha"],
        ["Renta media por persona", _fmt_eur(b["renta_persona"])],
        ["Renta neta media hogares (Urban Audit)", _fmt_eur(b["renta_hogares"])],
        ["Tasa de paro registrado", _fmt_pct(b["tasa_paro"])],
        ["% población migrante", _fmt_pct(b["pct_migrantes"])],
        ["% mayores de 65 años", _fmt_pct(b["pct_mayores_65"])],
        ["Edad media", f"{_fmt_num(b['edad_media'])} años"],
        ["Índice de vulnerabilidad territorial", _fmt_num(b["indice_vuln"])],
    ]
    t2 = Table(econ_data, colWidths=[10*cm, 7*cm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), C_DARK),
        ("TEXTCOLOR",  (0,0), (-1,0), colors.white),
        ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE",   (0,0), (-1,-1), 9),
        ("GRID",       (0,0), (-1,-1), 0.25, colors.lightgrey),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, C_LIGHT_BG]),
        ("LEFTPADDING",(0,0), (-1,-1), 6),
        ("RIGHTPADDING",(0,0),(-1,-1), 6),
        ("TOPPADDING", (0,0), (-1,-1), 4),
        ("BOTTOMPADDING",(0,0),(-1,-1), 4),
    ]))
    story.append(t2)

    # Evolución anual
    story.append(Paragraph("EVOLUCIÓN ANUAL 2019-2025", styles["MVH2"]))
    evol_rows = [["Año", "Total", "Peatones", "Graves", "Fallecidos"]]
    for e in evol:
        evol_rows.append([
            str(e["year"]),
            _fmt_num(int(e["n_total"])),
            _fmt_num(int(e["n_peatones"])),
            _fmt_num(int(e["n_graves"])),
            _fmt_num(int(e["n_fallecidos"])),
        ])
    t3 = Table(evol_rows, colWidths=[2*cm, 3.5*cm, 3.5*cm, 3.5*cm, 4.5*cm])
    t3.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), C_PRIMARY),
        ("TEXTCOLOR",  (0,0), (-1,0), colors.white),
        ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE",   (0,0), (-1,-1), 9),
        ("GRID",       (0,0), (-1,-1), 0.25, colors.lightgrey),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, C_LIGHT_BG]),
        ("ALIGN",      (1,0), (-1,-1), "CENTER"),
    ]))
    story.append(t3)

    # Tipos de accidente predominantes
    if por_tipo:
        story.append(Paragraph("TIPOS DE ACCIDENTE MÁS FRECUENTES",
                                  styles["MVH2"]))
        tipo_rows = [["Tipo de accidente", "Número", "% del total"]]
        total = int(b["n_total"])
        for p in por_tipo:
            pct = p["n"] / total * 100 if total else 0
            tipo_rows.append([
                p["tipo_accidente"],
                _fmt_num(int(p["n"])),
                _fmt_pct(pct, 1),
            ])
        t4 = Table(tipo_rows, colWidths=[10*cm, 3.5*cm, 3.5*cm])
        t4.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), C_DARK),
            ("TEXTCOLOR",  (0,0), (-1,0), colors.white),
            ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
            ("FONTSIZE",   (0,0), (-1,-1), 9),
            ("GRID",       (0,0), (-1,-1), 0.25, colors.lightgrey),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, C_LIGHT_BG]),
            ("ALIGN",      (1,0), (-1,-1), "CENTER"),
        ]))
        story.append(t4)

    # Pie
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=0.5, color=C_SECOND))
    story.append(Paragraph(
        f"Fuente de datos: Portal de Datos Abiertos del Ayuntamiento de Madrid "
        f"(accidentes de tráfico 2019-2025, Panel de indicadores de distritos y "
        f"barrios 2023) y geometrías del Geoportal. Informe generado "
        f"automáticamente por Madrid a pie el {date.today().strftime('%d/%m/%Y')}. "
        f"Dataevidence.tech y Grupo Ciberimaginario · Universidad Rey Juan Carlos. "
        f"Consulta completa en madridapie.ciberimaginario.cloud",
        styles["MVSmall"]))

    doc.build(story)
    buf.seek(0)

    return send_file(buf, mimetype="application/pdf",
                      as_attachment=True,
                      download_name=f"madridapie_{b['cod_barrio']:03d}_{b['nom_barrio'].replace(' ', '_')}.pdf")
