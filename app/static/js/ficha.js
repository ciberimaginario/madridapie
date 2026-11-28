/* ==========================================================================
   Madrid Vertical · ficha.js
   Gráficos y mapa para la ficha individual de un barrio
   ========================================================================== */

(function() {
  const D = window.FICHA_DATA;
  if (!D) return;

  const COLOR_P = '#8f1000';
  const COLOR_2 = '#666666';

  const COMMON_LAYOUT = {
    font: { family: 'Open Sans, sans-serif', color: '#333', size: 12 },
    plot_bgcolor: '#fff',
    paper_bgcolor: '#fff',
    margin: { l: 50, r: 20, t: 30, b: 50 }
  };

  // EVOLUCIÓN ANUAL
  Plotly.newPlot('chart-evolucion', [
    {
      x: D.evolucion.map(e => e.year),
      y: D.evolucion.map(e => e.n_total),
      type: 'bar',
      name: 'Total',
      marker: { color: COLOR_2 },
      yaxis: 'y'
    },
    {
      x: D.evolucion.map(e => e.year),
      y: D.evolucion.map(e => e.n_peatones),
      type: 'scatter',
      mode: 'lines+markers',
      name: 'Peatones',
      line: { color: COLOR_P, width: 3 },
      marker: { size: 8 },
      yaxis: 'y2'
    }
  ], {
    ...COMMON_LAYOUT,
    xaxis: { title: 'Año', dtick: 1 },
    yaxis: { title: 'Total implicados' },
    yaxis2: { title: 'Peatones', overlaying: 'y', side: 'right' },
    legend: { x: 0, y: 1.12, orientation: 'h' },
    margin: { l: 55, r: 55, t: 40, b: 50 }
  }, { responsive: true, displaylogo: false });

  // PATRÓN HORARIO
  Plotly.newPlot('chart-hora', [
    {
      x: D.por_hora.map(h => h.hour),
      y: D.por_hora.map(h => h.n_total),
      type: 'bar',
      name: 'Total',
      marker: { color: COLOR_2 }
    },
    {
      x: D.por_hora.map(h => h.hour),
      y: D.por_hora.map(h => h.n_peatones),
      type: 'bar',
      name: 'Peatones',
      marker: { color: COLOR_P }
    }
  ], {
    ...COMMON_LAYOUT,
    xaxis: { title: 'Hora del día', dtick: 2 },
    yaxis: { title: 'Nº implicados' },
    barmode: 'overlay',
    legend: { x: 0, y: 1.12, orientation: 'h' }
  }, { responsive: true, displaylogo: false });

  // TIPOS DE ACCIDENTE
  Plotly.newPlot('chart-tipos', [
    {
      x: D.por_tipo.map(t => t.n),
      y: D.por_tipo.map(t => t.tipo_accidente),
      type: 'bar',
      orientation: 'h',
      marker: { color: COLOR_P }
    }
  ], {
    ...COMMON_LAYOUT,
    xaxis: { title: 'Nº accidentes' },
    yaxis: { autorange: 'reversed' },
    margin: { l: 160, r: 20, t: 30, b: 50 }
  }, { responsive: true, displaylogo: false });

  // MAPA DE PUNTOS DEL BARRIO
  if (D.accidentes_sample && D.accidentes_sample.length > 0) {
    // Centroide aproximado a partir de la media
    const lats = D.accidentes_sample.map(a => a.lat).filter(x => x);
    const lons = D.accidentes_sample.map(a => a.lon).filter(x => x);
    if (lats.length > 0) {
      // Las coords en BD son UTM, hay que convertirlas a lat/lon WGS84
      // (ya convertidas en la capa de accidentes del GeoJSON general)
      // En este caso, usamos media UTM y el mapa base sirve de referencia
      // Truco: para la versión server-side usamos coordenadas UTM con una transformación simple
      // válida para Madrid:
      const mapa = L.map('mapa-barrio', {
        scrollWheelZoom: false,
        zoomControl: true
      });
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', {
        attribution: '&copy; Esri / OSM',
        maxNativeZoom: 16,
        maxZoom: 19
      }).addTo(mapa);
      L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}', {
        maxNativeZoom: 16,
        maxZoom: 19
      }).addTo(mapa);

      // Conversión UTM ETRS89 zone 30N → WGS84 aproximada (válida para Madrid ±10km)
      // origen de referencia: 440000, 4474000 ≈ 40.42, -3.70
      function utmToLatLon(x, y) {
        const lat = 40.42 + (y - 4474000) / 111000;
        const lon = -3.70 + (x - 440000) / (111000 * Math.cos(40.42 * Math.PI / 180));
        return [lat, lon];
      }

      const bounds = [];
      D.accidentes_sample.forEach(a => {
        if (a.lat && a.lon) {
          const [lat, lon] = utmToLatLon(a.lon, a.lat);  // lon=x_utm, lat=y_utm en nuestra BD
          bounds.push([lat, lon]);
          const color = a.tipo_persona === 'Peatón' ? COLOR_P : '#999';
          const radius = a.gravedad_nivel === 'Fallecido' ? 8 :
                         a.gravedad_nivel === 'Grave' ? 6 : 3;
          L.circleMarker([lat, lon], {
            color: color, radius: radius,
            fillOpacity: 0.6, weight: 1
          }).addTo(mapa).bindPopup(
            `<b>${a.fecha}</b><br>${a.tipo_accidente}<br>` +
            `${a.tipo_persona} (${a.gravedad_nivel})<br>` +
            `${a.tipo_vehiculo}`
          );
        }
      });
      if (bounds.length > 0) {
        mapa.fitBounds(bounds, { padding: [20, 20] });
      } else {
        mapa.setView([40.42, -3.70], 13);
      }
    }
  }
})();
