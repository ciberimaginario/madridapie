/* ==========================================================================
   Madrid Vertical · ranking.js
   Tabla ordenable, búsqueda y gráficos de dispersión con Plotly
   ========================================================================== */

(function() {
  // ========== TABLA ORDENABLE ==========
  const table = document.getElementById('tabla-barrios');
  if (!table) return;
  const tbody = table.tBodies[0];

  let sortColumn = 'rank_pct_peatones';
  let sortAsc = true;

  function sortTable(colKey, type, ascending) {
    const rows = Array.from(tbody.rows);
    const ths = table.tHead.rows[0].cells;
    // Detectar columna index por data-col
    let idx = -1;
    for (let i = 0; i < ths.length; i++) {
      if (ths[i].getAttribute('data-col') === colKey) { idx = i; break; }
    }
    if (idx < 0) return;

    rows.sort((a, b) => {
      let aV = a.cells[idx].innerText.trim();
      let bV = b.cells[idx].innerText.trim();
      if (type === 'num') {
        aV = parseFloat(aV.replace(/[^\d,.-]/g, '').replace('.', '').replace(',', '.')) || 0;
        bV = parseFloat(bV.replace(/[^\d,.-]/g, '').replace('.', '').replace(',', '.')) || 0;
      }
      if (aV < bV) return ascending ? -1 : 1;
      if (aV > bV) return ascending ? 1 : -1;
      return 0;
    });
    rows.forEach(r => tbody.appendChild(r));
  }

  // Click en cabeceras
  table.tHead.querySelectorAll('th[data-col]').forEach(th => {
    th.addEventListener('click', () => {
      const col = th.getAttribute('data-col');
      const type = th.getAttribute('data-type') || 'str';
      if (sortColumn === col) { sortAsc = !sortAsc; }
      else { sortColumn = col; sortAsc = type === 'num' ? false : true; }
      sortTable(col, type, sortAsc);
    });
  });

  // ========== BÚSQUEDA ==========
  const search = document.getElementById('search-box');
  if (search) {
    search.addEventListener('input', e => {
      const q = e.target.value.toLowerCase().trim();
      Array.from(tbody.rows).forEach(r => {
        const txt = r.getAttribute('data-busqueda') || '';
        r.style.display = txt.includes(q) ? '' : 'none';
      });
    });
  }

  // ========== SCATTER PLOTS ==========
  const B = window.BARRIOS_DATA || [];

  function scatter(divId, xKey, yKey, xLabel, yLabel, config = {}) {
    const x = [], y = [], text = [];
    B.forEach(b => {
      if (b[xKey] !== null && b[yKey] !== null && b[xKey] !== undefined && b[yKey] !== undefined) {
        x.push(b[xKey]);
        y.push(b[yKey]);
        text.push(`<b>${b.nom_barrio}</b><br>${b.nom_distrito}<br>` +
                  `${xLabel}: ${typeof b[xKey] === 'number' ? b[xKey].toFixed(2) : b[xKey]}<br>` +
                  `${yLabel}: ${typeof b[yKey] === 'number' ? b[yKey].toFixed(2) : b[yKey]}`);
      }
    });

    // Línea de regresión (least squares)
    let regLine = null;
    if (x.length > 2) {
      const n = x.length;
      const mx = x.reduce((a,b)=>a+b,0)/n;
      const my = y.reduce((a,b)=>a+b,0)/n;
      let num = 0, den = 0;
      for (let i=0; i<n; i++) { num += (x[i]-mx)*(y[i]-my); den += (x[i]-mx)**2; }
      const slope = num/den;
      const intercept = my - slope*mx;
      const xMin = Math.min(...x), xMax = Math.max(...x);
      regLine = {
        x: [xMin, xMax],
        y: [slope*xMin + intercept, slope*xMax + intercept],
        mode: 'lines',
        line: { color: '#8f1000', width: 2, dash: 'dash' },
        hoverinfo: 'skip',
        showlegend: false,
        name: 'Tendencia'
      };

      // Calcular r
      let ssXY = 0, ssXX = 0, ssYY = 0;
      for (let i=0; i<n; i++) {
        ssXY += (x[i]-mx)*(y[i]-my);
        ssXX += (x[i]-mx)**2;
        ssYY += (y[i]-my)**2;
      }
      const r = ssXY / Math.sqrt(ssXX * ssYY);
      config.rValue = r;
    }

    const traces = [
      {
        x, y, text,
        mode: 'markers',
        type: 'scatter',
        marker: {
          size: 9,
          color: '#8f1000',
          opacity: 0.65,
          line: { color: '#fff', width: 1 }
        },
        hovertemplate: '%{text}<extra></extra>',
        name: 'Barrios'
      }
    ];
    if (regLine) traces.push(regLine);

    const layout = {
      font: { family: 'Open Sans, sans-serif', color: '#333' },
      xaxis: { title: xLabel, gridcolor: '#eee' },
      yaxis: { title: yLabel, gridcolor: '#eee' },
      margin: { l: 60, r: 20, t: 40, b: 60 },
      plot_bgcolor: '#fff',
      paper_bgcolor: '#fff',
      showlegend: false,
      annotations: config.rValue !== undefined ? [{
        x: 0.98, y: 0.02, xref: 'paper', yref: 'paper',
        xanchor: 'right', yanchor: 'bottom',
        text: `<b>r = ${config.rValue >= 0 ? '+' : ''}${config.rValue.toFixed(3)}</b>`,
        showarrow: false,
        bgcolor: '#eee',
        bordercolor: '#8f1000',
        borderwidth: 1,
        font: { size: 13, color: '#8f1000' }
      }] : []
    };

    Plotly.newPlot(divId, traces, layout, { responsive: true, displaylogo: false });
  }

  scatter('scatter1', 'renta_persona', 'pct_peatones',
          'Renta por persona (€)', '% peatones sobre total');
  scatter('scatter2', 'renta_persona', 'severidad_por_mil',
          'Renta por persona (€)', 'Severidad ‰');
  scatter('scatter3', 'tasa_paro', 'indice_vuln',
          'Tasa de paro (%)', 'Índice de vulnerabilidad');
  scatter('scatter4', 'indice_vuln', 'severidad_por_mil',
          'Índice de vulnerabilidad', 'Severidad ‰');
  scatter('scatter5', 'intensidad_media', 'pct_peatones',
          'Intensidad media (veh/15min)', '% peatones sobre total');
  scatter('scatter6', 'vmed_pond', 'pct_peatones',
          'Velocidad media (km/h)', '% peatones sobre total');
  scatter('scatter7', 'n_carriles_pond', 'pct_peatones',
          'Nº carriles ponderado', '% peatones sobre total');
  scatter('scatter8', 'ancho_medio_pond', 'tasa_total_1000_ano',
          'Ancho medio calzada (m)', 'Accidentes / 1.000 hab / año');
})();
