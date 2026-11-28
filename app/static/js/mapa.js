/* ==========================================================================
   Madrid Vertical · mapa.js
   Mapa coroplético de los 131 barrios con Leaflet
   ========================================================================== */

(function() {
  const map = L.map('mapa-leaflet').setView([40.42, -3.70], 11);

  // Fondo neutro (Esri World Light Gray; CARTO ya exige clave)
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
    attribution: 'Teselas &copy; Esri &mdash; Esri, HERE, Garmin, &copy; colaboradores de OpenStreetMap',
    maxNativeZoom: 16,
    maxZoom: 19
  }).addTo(map);
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}', {
    maxNativeZoom: 16,
    maxZoom: 19
  }).addTo(map);

  // Configuración de métricas
  const REDS = ['#f8e4e2', '#efb6b0', '#e68a82', '#dd6058', '#c8382e', '#8f1000', '#5a0800'];
  const BLUES_INV = ['#8f1000', '#c8382e', '#e68a82', '#efb6b0', '#cde8f6', '#7fb8dc', '#2e6d9c'];
  const ORANGES = ['#fff5e6', '#ffd9a8', '#ffb976', '#ff9043', '#e26b1a', '#a64a08', '#6b2e00'];
  const PURPLES = ['#f3eaf5', '#dcc4e2', '#b58dc4', '#8c5fa3', '#643685', '#3e1c5b', '#23103a'];

  const METRIC_CONFIG = {
    // ── Siniestralidad
    pct_peatones: {
      label: '% peatones sobre el total',
      format: v => v !== null ? v.toFixed(2) + '%' : '—',
      scale: [1.0, 2.0, 2.8, 3.6, 4.4, 5.5, 7.5],
      colors: REDS
    },
    severidad_por_mil: {
      label: 'Severidad (‰ siniestros)',
      format: v => v !== null ? v.toFixed(1) + '‰' : '—',
      scale: [3, 7, 10, 13, 16, 19, 25],
      colors: REDS
    },
    tasa_peaton_1000_ano: {
      label: 'Peatones / 1.000 hab / año',
      format: v => v !== null ? v.toFixed(2) : '—',
      scale: [0.2, 0.4, 0.6, 0.8, 1.2, 2.0, 4.5],
      colors: REDS
    },
    // ── Socioeconómico (escala inversa: alto = azul, bajo = rojo)
    renta_persona: {
      label: 'Renta por persona (€)',
      format: v => v !== null ? v.toLocaleString('es') + ' €' : '—',
      scale: [10000, 14000, 18000, 22000, 26000, 32000, 40000],
      colors: BLUES_INV
    },
    renta_hogares: {
      label: 'Renta neta hogares (€)',
      format: v => v !== null ? v.toLocaleString('es') + ' €' : '—',
      scale: [25000, 35000, 45000, 55000, 65000, 80000, 100000],
      colors: BLUES_INV
    },
    tasa_paro: {
      label: 'Tasa de paro (%)',
      format: v => v !== null ? v.toFixed(2) + '%' : '—',
      scale: [3, 4.5, 5.5, 6.5, 7.5, 9, 12],
      colors: REDS
    },
    indice_vuln: {
      label: 'Índice de vulnerabilidad',
      format: v => v !== null ? v.toFixed(4) : '—',
      scale: [0.005, 0.0065, 0.008, 0.0095, 0.011, 0.013, 0.016],
      colors: REDS
    },
    // ── Tráfico y diseño viario
    intensidad_media: {
      label: 'Intensidad media (veh/15 min)',
      format: v => v !== null ? Math.round(v).toLocaleString('es') : '—',
      scale: [50, 120, 220, 350, 500, 700, 1100],
      colors: ORANGES
    },
    vmed_pond: {
      label: 'Velocidad media (km/h)',
      format: v => v !== null ? v.toFixed(1) + ' km/h' : 'Sin estación',
      scale: [25, 32, 40, 48, 55, 65, 80],
      colors: ORANGES
    },
    ancho_medio_pond: {
      label: 'Ancho medio de calzada (m)',
      format: v => v !== null ? v.toFixed(1) + ' m' : '—',
      scale: [5, 6.5, 8, 10, 13, 17, 22],
      colors: PURPLES
    },
    n_carriles_pond: {
      label: 'Nº de carriles ponderado',
      format: v => v !== null ? v.toFixed(2) : '—',
      scale: [1.2, 1.5, 1.8, 2.1, 2.4, 2.8, 3.5],
      colors: PURPLES
    }
  };

  let geojsonLayer = null;
  let currentMetric = 'pct_peatones';
  let geoData = null;

  // Color picker según el valor
  // null/undefined → gris específico de "sin dato" (identificable en la leyenda)
  const COLOR_NO_DATA = '#cfcfcf';
  function getColor(val, config) {
    if (val === null || val === undefined || (typeof val === 'number' && isNaN(val))) {
      return COLOR_NO_DATA;
    }
    const s = config.scale, c = config.colors;
    for (let i = 0; i < s.length; i++) {
      if (val <= s[i]) return c[i];
    }
    return c[c.length - 1];
  }

  // Style para cada feature
  function styleFeature(feature) {
    const config = METRIC_CONFIG[currentMetric];
    const val = feature.properties[currentMetric];
    const noData = (val === null || val === undefined || (typeof val === 'number' && isNaN(val)));
    return {
      fillColor: getColor(val, config),
      weight: 1,
      opacity: 1,
      color: noData ? '#aaaaaa' : '#ffffff',
      fillOpacity: noData ? 0.5 : 0.85,
      // Patrón rayado opcional para "sin dato": clase css que se aplicará después
      className: noData ? 'no-data-tile' : ''
    };
  }

  // Tooltip con info
  function onEachFeature(feature, layer) {
    const p = feature.properties;
    const config = METRIC_CONFIG[currentMetric];
    const valActual = p[currentMetric];
    const noData = (valActual === null || valActual === undefined || (typeof valActual === 'number' && isNaN(valActual)));
    const valFormatted = noData ? '<em style="color:#999; font-style:italic;">Sin dato</em>' : config.format(valActual);

    const html = `
      <div style="font-family: 'Open Sans', sans-serif; min-width: 220px;">
        <div style="font-weight: 700; font-size: 1rem; color: #8f1000; margin-bottom: 4px;">
          ${p.nom_barrio}
        </div>
        <div style="font-size: 0.82rem; color: #666; margin-bottom: 10px;">
          Distrito de ${p.nom_distrito}
        </div>
        <table style="font-size: 0.82rem; border-collapse: collapse;">
          <tr><td style="padding-right: 8px; color: #666;"><strong>${config.label}</strong></td>
              <td style="font-weight: 600; color: #8f1000;">${valFormatted}</td></tr>
          <tr><td style="padding-right: 8px; color: #666;">% peatones</td>
              <td style="font-weight: 600;">${p.pct_peatones !== null ? p.pct_peatones.toFixed(2) + '%' : '—'}</td></tr>
          <tr><td style="padding-right: 8px; color: #666;">Severidad</td>
              <td style="font-weight: 600;">${p.severidad_por_mil !== null ? p.severidad_por_mil.toFixed(1) + '‰' : '—'}</td></tr>
          <tr><td style="padding-right: 8px; color: #666;">Peatones atropellados</td>
              <td style="font-weight: 600;">${p.n_peatones}</td></tr>
          <tr><td style="padding-right: 8px; color: #666;">Renta por persona</td>
              <td style="font-weight: 600;">${p.renta_persona !== null ? p.renta_persona.toLocaleString('es') + ' €' : '—'}</td></tr>
          <tr><td style="padding-right: 8px; color: #666;">Población</td>
              <td style="font-weight: 600;">${p.poblacion !== null ? p.poblacion.toLocaleString('es') : '—'}</td></tr>
        </table>
        <div style="margin-top: 10px; padding-top: 8px; border-top: 1px solid #eee; font-size: 0.8rem;">
          <a href="/barrio/${p.cod_barrio}" style="color: #8f1000; font-weight: 600;">Ver ficha completa →</a>
        </div>
      </div>`;
    layer.bindPopup(html, { maxWidth: 300 });

    layer.on({
      mouseover: e => {
        e.target.setStyle({ weight: 3, color: '#333', fillOpacity: 0.95 });
        e.target.bringToFront();
      },
      mouseout: e => geojsonLayer.resetStyle(e.target),
      click: e => {
        map.fitBounds(e.target.getBounds(), { padding: [20, 20], maxZoom: 14 });
      }
    });
  }

  // LEYENDA
  const legend = L.control({ position: 'bottomright' });
  legend.onAdd = function() {
    this._div = L.DomUtil.create('div', 'legend');
    return this._div;
  };
  legend.update = function() {
    const config = METRIC_CONFIG[currentMetric];
    let html = `<div class="legend-title">${config.label}</div>`;
    const s = config.scale, c = config.colors;
    for (let i = 0; i < c.length; i++) {
      const lo = i === 0 ? 0 : s[i-1];
      const hi = s[i];
      html += `<div class="legend-item">
        <span class="legend-color" style="background:${c[i]};"></span>
        ${lo.toLocaleString('es')}–${hi.toLocaleString('es')}</div>`;
    }
    // ¿Hay barrios sin dato para este indicador?
    if (geoData) {
      const noDataCount = geoData.features.filter(f => {
        const v = f.properties[currentMetric];
        return v === null || v === undefined || (typeof v === 'number' && isNaN(v));
      }).length;
      if (noDataCount > 0) {
        html += `<div class="legend-item" style="margin-top:6px; padding-top:6px; border-top:1px solid #e8e8e8;">
          <span class="legend-color" style="background:${COLOR_NO_DATA}; border:1px dashed #999;"></span>
          Sin dato (${noDataCount} barrios)</div>`;

        // Nota explicativa solo para velocidad
        if (currentMetric === 'vmed_pond') {
          html += `<div style="font-size:0.7rem; color:#888; margin-top:6px; font-style:italic; max-width:200px; line-height:1.3;">
            La velocidad solo se mide en estaciones específicas (M-30 y grandes vías).
            Los barrios sin estaciones quedan en gris.</div>`;
        }
      }
    }
    this._div.innerHTML = html;
  };
  legend.addTo(map);

  // Actualizar mapa cuando cambia el indicador
  function updateMetric(newMetric) {
    currentMetric = newMetric;
    if (geojsonLayer) {
      geojsonLayer.setStyle(styleFeature);
    }
    legend.update();
    // Botones activos
    document.querySelectorAll('.map-control-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.metric === newMetric);
    });
  }

  // Event listeners de botones
  document.querySelectorAll('.map-control-btn').forEach(btn => {
    btn.addEventListener('click', () => updateMetric(btn.dataset.metric));
  });

  // Cargar GeoJSON
  fetch('/api/geojson')
    .then(r => r.json())
    .then(data => {
      geoData = data;
      geojsonLayer = L.geoJSON(data, {
        style: styleFeature,
        onEachFeature: onEachFeature
      }).addTo(map);
      legend.update();
      map.fitBounds(geojsonLayer.getBounds(), { padding: [20, 20] });
    })
    .catch(err => {
      console.error('Error cargando GeoJSON:', err);
      document.getElementById('mapa-leaflet').innerHTML =
        '<p style="padding:20px; text-align:center;">Error cargando el mapa.</p>';
    });
})();
