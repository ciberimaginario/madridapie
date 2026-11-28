/* ==========================================================================
   MADRID A PIE · reportaje.js
   Scrollytelling + gráficos contextualizados
   ========================================================================== */

(function() {
  // === PROGRESS BAR =======================================================
  const progressBar = document.getElementById("progress-bar");
  if (progressBar) {
    function updateProgress() {
      const h = document.documentElement;
      const total = h.scrollHeight - h.clientHeight;
      const pct = Math.min(100, Math.max(0, (h.scrollTop / total) * 100));
      progressBar.style.width = pct + "%";
    }
    window.addEventListener("scroll", updateProgress, { passive: true });
    updateProgress();
  }

  // === REVEAL ON SCROLL ====================================================
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (e.isIntersecting) {
        e.target.classList.add("visible");
        observer.unobserve(e.target);
      }
    });
  }, { threshold: 0.12 });
  document.querySelectorAll(".reveal").forEach((el) => observer.observe(el));

  // === CHAPTER NAVIGATION ACTIVE STATE =====================================
  const chapters = document.querySelectorAll(".chapter[id]");
  const navLinks = document.querySelectorAll(".chapter-nav a");
  const navObserver = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (e.isIntersecting) {
        const id = e.target.id;
        navLinks.forEach((a) => {
          a.classList.toggle("active", a.getAttribute("href") === "#" + id);
        });
      }
    });
  }, { threshold: 0.3, rootMargin: "-30% 0px -30% 0px" });
  chapters.forEach((c) => navObserver.observe(c));

  // === GRÁFICOS PLOTLY =====================================================
  const SUM = window.REPORTAJE_DATA;
  if (!SUM) return;

  const COLOR_PRIMARY = "#8f1000";
  const COLOR_ACCENT = "#b1040e";
  const COLOR_INK = "#1f1f1f";
  const COLOR_MUTED = "#888";
  const COLOR_BG = "#fafaf8";

  const FONT = { family: "'Open Sans', sans-serif", color: COLOR_INK, size: 13 };

  function makeScatter(divId, xKey, yKey, xLabel, yLabel, opts = {}) {
    const div = document.getElementById(divId);
    if (!div) return;
    const data = SUM.barrios || [];
    const x = [], y = [], text = [];
    data.forEach((b) => {
      if (b[xKey] != null && b[yKey] != null) {
        x.push(b[xKey]);
        y.push(b[yKey]);
        text.push(`<b>${b.nom_barrio}</b><br>${b.nom_distrito}<br>` +
                  `${xLabel}: ${formatNum(b[xKey])}<br>` +
                  `${yLabel}: ${formatNum(b[yKey])}`);
      }
    });

    // Linea de regresión
    let regLine = null, rValue = null;
    if (x.length > 5) {
      const n = x.length;
      const mx = x.reduce((a, b) => a + b, 0) / n;
      const my = y.reduce((a, b) => a + b, 0) / n;
      let sxx = 0, syy = 0, sxy = 0;
      for (let i = 0; i < n; i++) {
        sxx += (x[i] - mx) ** 2;
        syy += (y[i] - my) ** 2;
        sxy += (x[i] - mx) * (y[i] - my);
      }
      const slope = sxy / sxx;
      const intercept = my - slope * mx;
      const xMin = Math.min(...x), xMax = Math.max(...x);
      regLine = {
        x: [xMin, xMax],
        y: [slope * xMin + intercept, slope * xMax + intercept],
        mode: "lines",
        line: { color: COLOR_PRIMARY, width: 2.5, dash: "dot" },
        hoverinfo: "skip",
        showlegend: false
      };
      rValue = sxy / Math.sqrt(sxx * syy);
    }

    // Highlight de barrios destacados (opcional)
    const highlights = opts.highlights || [];
    const hIdx = highlights.map(h => data.findIndex(b => b.nom_barrio === h));

    const traces = [{
      x, y, text,
      mode: "markers",
      type: "scatter",
      marker: {
        size: 8,
        color: x.map((_, i) => hIdx.includes(i) ? COLOR_ACCENT : "rgba(143,16,0,0.45)"),
        line: { color: "#fff", width: 1 }
      },
      hovertemplate: "%{text}<extra></extra>"
    }];
    if (regLine) traces.push(regLine);

    // Anotaciones de barrios destacados
    const annotations = [];
    if (rValue !== null) {
      annotations.push({
        x: 0.98, y: 0.02, xref: "paper", yref: "paper",
        xanchor: "right", yanchor: "bottom",
        text: `<b>r = ${rValue >= 0 ? "+" : ""}${rValue.toFixed(3)}</b>`,
        showarrow: false,
        bgcolor: "rgba(255,255,255,0.95)",
        bordercolor: COLOR_PRIMARY,
        borderwidth: 1,
        borderpad: 6,
        font: { size: 14, color: COLOR_PRIMARY, family: "'Open Sans', sans-serif" }
      });
    }
    highlights.forEach((name) => {
      const b = data.find(b => b.nom_barrio === name);
      if (b && b[xKey] != null && b[yKey] != null) {
        annotations.push({
          x: b[xKey], y: b[yKey],
          text: `<b>${name}</b>`,
          showarrow: true,
          arrowhead: 0,
          arrowcolor: COLOR_ACCENT,
          ax: opts.annotationOffset?.[name]?.[0] || 30,
          ay: opts.annotationOffset?.[name]?.[1] || -25,
          bgcolor: "rgba(255,255,255,0.95)",
          bordercolor: COLOR_ACCENT,
          borderwidth: 1,
          borderpad: 4,
          font: { size: 11, family: "'Open Sans', sans-serif", color: COLOR_ACCENT }
        });
      }
    });

    const layout = {
      font: FONT,
      xaxis: { title: { text: xLabel }, gridcolor: "#e8e8e8", zerolinecolor: "#ccc" },
      yaxis: { title: { text: yLabel }, gridcolor: "#e8e8e8", zerolinecolor: "#ccc" },
      margin: { l: 60, r: 30, t: 30, b: 60 },
      plot_bgcolor: "#fff",
      paper_bgcolor: "#fff",
      showlegend: false,
      annotations
    };

    Plotly.newPlot(divId, traces, layout, { responsive: true, displaylogo: false, displayModeBar: false });
  }

  function formatNum(v) {
    if (typeof v !== "number") return v;
    if (v >= 1000) return v.toLocaleString("es");
    if (v % 1 === 0) return v.toString();
    return v.toFixed(2);
  }

  // === MAPA COROPLÉTICO INLINE ============================================
  function makeChoropleth(divId, metric, opts = {}) {
    const el = document.getElementById(divId);
    if (!el || !SUM.geojson) return;

    const map = L.map(divId, {
      zoomControl: false,
      scrollWheelZoom: false,
      attributionControl: false,
      dragging: true,
      doubleClickZoom: false
    }).setView([40.42, -3.70], 11);

    L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      maxNativeZoom: 16
    }).addTo(map);

    const scale = opts.scale || [1, 2, 3, 4, 5, 6, 7];
    const colors = opts.colors || [
      "#fbe9e7", "#f5b9b4", "#ec8a82", "#dd5a52", "#c8382e", "#a51d12", "#7a0e08"
    ];
    function getColor(v) {
      if (v == null) return "#ddd";
      for (let i = 0; i < scale.length; i++) {
        if (v <= scale[i]) return colors[i];
      }
      return colors[colors.length - 1];
    }

    L.geoJSON(SUM.geojson, {
      style: (f) => ({
        fillColor: getColor(f.properties[metric]),
        weight: 0.5,
        color: "#fff",
        fillOpacity: 0.85
      }),
      onEachFeature: (f, layer) => {
        const p = f.properties;
        layer.bindTooltip(
          `<b>${p.nom_barrio}</b><br>${opts.label || metric}: ${formatNum(p[metric])}`,
          { sticky: true, direction: "top" }
        );
      }
    }).addTo(map);

    map.fitBounds([[40.31, -3.84], [40.55, -3.55]]);
    return map;
  }

  // ==========================================================================
  // CONFIGURACIÓN DE GRÁFICOS POR CAPÍTULO
  // ==========================================================================

  // CAP 1 - Renta x % peatones
  makeScatter("scatter-renta-peatones",
    "renta_hogares", "pct_peatones",
    "Renta neta media de los hogares (€)",
    "% peatones sobre el total de implicados",
    {
      highlights: ["Sol", "Embajadores", "San Diego", "Recoletos"],
      annotationOffset: {
        "Sol": [40, -30],
        "Recoletos": [-20, -30]
      }
    }
  );

  // CAP 2 - Renta x severidad
  makeScatter("scatter-renta-severidad",
    "renta_persona", "severidad_por_mil",
    "Renta media disponible por persona (€)",
    "Severidad: graves+fallecidos por mil siniestros",
    {
      highlights: ["Almagro", "Recoletos", "Castellana", "Atalaya"],
      annotationOffset: {
        "Almagro": [-20, -25],
        "Recoletos": [30, 20]
      }
    }
  );

  // CAP 3 - Intensidad x % peatones (el GIRO)
  makeScatter("scatter-intensidad-peatones",
    "intensidad_media", "pct_peatones",
    "Intensidad media de tráfico (vehículos / 15 min)",
    "% peatones sobre el total de implicados",
    {
      highlights: ["Atalaya", "Atocha", "Acacias", "Sol"],
      annotationOffset: {
        "Atalaya": [30, -10],
        "Acacias": [40, 0],
        "Sol": [-30, -25]
      }
    }
  );

  // CAP 4 - Velocidad x severidad
  makeScatter("scatter-velocidad-severidad",
    "vmed_pond", "severidad_por_mil",
    "Velocidad media de circulación (km/h)",
    "Severidad: graves+fallecidos por mil siniestros",
    {
      highlights: ["Nueva España", "Acacias", "Atocha", "Comillas"]
    }
  );

  // === MAPAS COROPLÉTICOS ==================================================
  // Cargar GeoJSON una vez y luego pintar los mapas
  fetch("/api/geojson")
    .then((r) => r.json())
    .then((geo) => {
      SUM.geojson = geo;

      makeChoropleth("map-pct-peatones", "pct_peatones", {
        label: "% peatones",
        scale: [1.5, 2.2, 2.9, 3.6, 4.3, 5.0, 7.5]
      });
      makeChoropleth("map-severidad", "severidad_por_mil", {
        label: "Severidad ‰",
        scale: [4, 7, 10, 13, 16, 19, 25]
      });
      makeChoropleth("map-intensidad", "intensidad_media", {
        label: "Intensidad veh/15min",
        scale: [50, 120, 220, 350, 500, 700, 1100]
      });
    });

  // === SLIDER COMPARATIVA · 2 MAPAS Atocha ↔ Acacias ====================
  (function() {
    var slider = document.getElementById("compare-atocha-acacias");
    if (!slider || typeof L === "undefined") return;
    var input = document.getElementById("compare-input");
    var leftEl = document.getElementById("compare-map-left");
    var rightEl = document.getElementById("compare-map-right");
    var handle = slider.querySelector(".compare-handle");

    // Códigos de barrio: Atocha = 27, Acacias = 22
    var COD_ATOCHA = 27, COD_ACACIAS = 22;
    var ZOOM = 15;

    function createMap(el, center) {
      return L.map(el, {
        center: center, zoom: ZOOM,
        zoomControl: false, scrollWheelZoom: false,
        doubleClickZoom: false, dragging: false,
        attributionControl: false
      });
    }

    var mapLeft = createMap(leftEl, [40.4067, -3.6905]);   // Atocha
    var mapRight = createMap(rightEl, [40.4040, -3.7110]); // Acacias

    var tileURL = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}";
    var labelsURL = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}";
    [mapLeft, mapRight].forEach(function(m) {
      L.tileLayer(tileURL, { maxNativeZoom: 16, maxZoom: 19 }).addTo(m);
      L.tileLayer(labelsURL, { maxNativeZoom: 16, maxZoom: 19 }).addTo(m);
    });

    function paintBarrio(map, geoData, codBarrio) {
      var feat = geoData.features.find(function(f) {
        return f.properties.cod_barrio === codBarrio;
      });
      if (!feat) return;
      var layer = L.geoJSON(feat, {
        style: { color: "#8f1000", weight: 3, fillColor: "#b1040e", fillOpacity: 0.18 }
      }).addTo(map);
      map.fitBounds(layer.getBounds(), { padding: [40, 40] });
    }

    function tryPaint() {
      if (SUM.geojson) {
        paintBarrio(mapLeft, SUM.geojson, COD_ATOCHA);
        paintBarrio(mapRight, SUM.geojson, COD_ACACIAS);
        return true;
      }
      return false;
    }
    if (!tryPaint()) {
      var checkInterval = setInterval(function() {
        if (tryPaint()) clearInterval(checkInterval);
      }, 200);
      setTimeout(function() { clearInterval(checkInterval); }, 10000);
    }

    function applyValue(v) {
      var pct = Math.max(0, Math.min(100, v));
      leftEl.style.clipPath = "polygon(0 0, " + pct + "% 0, " + pct + "% 100%, 0 100%)";
      handle.style.left = pct + "%";
    }
    applyValue(input.value);
    input.addEventListener("input", function() { applyValue(this.value); });

    // Drag directo
    var dragging = false;
    function onDrag(e) {
      if (!dragging) return;
      var rect = slider.getBoundingClientRect();
      var x = (e.touches ? e.touches[0].clientX : e.clientX) - rect.left;
      var pct = (x / rect.width) * 100;
      input.value = pct;
      applyValue(pct);
    }
    slider.addEventListener("mousedown", function(e) {
      if (e.target === input || e.target.closest(".compare-handle") || e.target === slider) {
        dragging = true; onDrag(e);
      }
    });
    document.addEventListener("mousemove", onDrag);
    document.addEventListener("mouseup", function() { dragging = false; });
    slider.addEventListener("touchstart", function(e) { dragging = true; onDrag(e); }, { passive: true });
    document.addEventListener("touchmove", onDrag, { passive: true });
    document.addEventListener("touchend", function() { dragging = false; });

    setTimeout(function() {
      mapLeft.invalidateSize();
      mapRight.invalidateSize();
    }, 500);
  })();

  // === BLOQUE MANUEL BECERRA · 4 mini-mapas ===============================
  (function() {
    if (typeof L === "undefined") return;
    var cells = document.querySelectorAll(".mb-map-cell");
    if (cells.length === 0) return;

    var tileURL = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}";
    var labelsURL = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}";
    var maps = [];

    cells.forEach(function(cell) {
      var cod = parseInt(cell.dataset.cod, 10);
      var mapEl = cell.querySelector(".mb-map");
      if (!mapEl) return;
      var m = L.map(mapEl, {
        zoomControl: false, scrollWheelZoom: false,
        doubleClickZoom: false, dragging: false,
        attributionControl: false
      });
      L.tileLayer(tileURL, { maxNativeZoom: 16, maxZoom: 19 }).addTo(m);
      L.tileLayer(labelsURL, { maxNativeZoom: 16, maxZoom: 19 }).addTo(m);
      maps.push({ map: m, cod: cod });
    });

    function paintAll() {
      if (!SUM.geojson) return false;
      maps.forEach(function(item) {
        var feat = SUM.geojson.features.find(function(f) {
          return f.properties.cod_barrio === item.cod;
        });
        if (!feat) return;
        var layer = L.geoJSON(feat, {
          style: { color: "#8f1000", weight: 3, fillColor: "#b1040e", fillOpacity: 0.20 }
        }).addTo(item.map);
        item.map.fitBounds(layer.getBounds(), { padding: [16, 16] });
      });
      return true;
    }
    if (!paintAll()) {
      var iv = setInterval(function() {
        if (paintAll()) clearInterval(iv);
      }, 200);
      setTimeout(function() { clearInterval(iv); }, 10000);
    }
    setTimeout(function() {
      maps.forEach(function(it) { it.map.invalidateSize(); });
    }, 500);
  })();

  // === DETECCIÓN AUTOMÁTICA DE IMÁGENES DE CAPÍTULOS =====================
  // Si existe /static/img/capN.jpg, la usa como fondo. Si no, fallback al gradient.
  document.querySelectorAll(".chapter-art[data-img]").forEach(function(el) {
    var src = "/static/img/" + el.dataset.img;
    var grad = el.dataset.grad || "grad-1";
    var img = new Image();
    img.onload = function() {
      el.style.backgroundImage = "url('" + src + "')";
      el.style.backgroundSize = "cover";
      el.style.backgroundPosition = "center";
      el.classList.add("has-image");
    };
    img.onerror = function() {
      el.classList.add("chapter-art-" + grad);
    };
    img.src = src;
  });
})();
