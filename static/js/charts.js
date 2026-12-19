/**
 * INDUSMART AI — Chart.js visualization builders
 */

const INDUSMART_COLORS = {
  navy: "#0F1E36",
  navyLight: "#27446D",
  teal: "#0D9488",
  tealBright: "#14B8A6",
  tealSoft: "rgba(13, 148, 136, 0.14)",
  amber: "#D97706",
  danger: "#DC2626",
  slate: "#64748B",
  grid: "#E2E8F0",
};

function configureChartDefaults() {
  if (typeof Chart === "undefined") return;
  Chart.defaults.font.family = '"Inter", "Segoe UI", Arial, sans-serif';
  Chart.defaults.color = "#475569";
}

function showChartError(canvasId, message) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !canvas.parentElement) return;
  canvas.parentElement.innerHTML = `<div class="d-flex align-items-center justify-content-center h-100 text-muted small"><i class="bi bi-exclamation-circle me-2"></i>${message}</div>`;
}

async function fetchJson(url) {
  const resp = await fetch(url, { credentials: "same-origin" });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  return resp.json();
}

/**
 * Dashboard main energy consumption trend chart (Daily / Weekly / Monthly toggle)
 */
let consumptionChartInstance = null;

async function loadConsumptionTrendChart(canvasId, granularity = "daily", unit = "") {
  if (typeof Chart === "undefined") return;
  configureChartDefaults();
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  try {
    const params = new URLSearchParams({ granularity });
    if (unit) params.set("unit", unit);
    const data = await fetchJson(`/api/consumption-trends?${params.toString()}`);

    if (consumptionChartInstance) {
      consumptionChartInstance.destroy();
    }

    const ctx = canvas.getContext("2d");
    const gradient = ctx.createLinearGradient(0, 0, 0, 260);
    gradient.addColorStop(0, "rgba(13, 148, 136, 0.28)");
    gradient.addColorStop(1, "rgba(13, 148, 136, 0.01)");

    consumptionChartInstance = new Chart(ctx, {
      type: "line",
      data: {
        labels: data.labels,
        datasets: [
          {
            label: "Energy Consumption (kWh)",
            data: data.energy,
            borderColor: INDUSMART_COLORS.teal,
            backgroundColor: gradient,
            borderWidth: 2.5,
            pointRadius: granularity === "daily" ? 2.5 : 3.5,
            pointHoverRadius: 6,
            pointBackgroundColor: INDUSMART_COLORS.navy,
            fill: true,
            tension: 0.32,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: true, position: "top", align: "end" },
          tooltip: {
            backgroundColor: INDUSMART_COLORS.navy,
            padding: 10,
            callbacks: {
              label: (item) => `${item.dataset.label}: ${Number(item.raw).toLocaleString()} kWh`,
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { maxRotation: 35, minRotation: 0, maxTicksLimit: 12 },
          },
          y: {
            grid: { color: INDUSMART_COLORS.grid },
            beginAtZero: false,
            ticks: {
              callback: (v) => `${Number(v).toLocaleString()}`,
            },
          },
        },
      },
    });
  } catch (err) {
    showChartError(canvasId, "Unable to load energy trend chart.");
  }
}

/**
 * Production unit breakdown horizontal bar / doughnut chart
 */
async function loadUnitBreakdownChart(canvasId, chartType = "bar") {
  if (typeof Chart === "undefined") return;
  configureChartDefaults();
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  try {
    const data = await fetchJson("/api/unit-breakdown");
    const palette = ["#0F1E36", "#0D9488", "#27446D", "#14B8A6", "#64748B"];

    if (chartType === "doughnut") {
      new Chart(canvas.getContext("2d"), {
        type: "doughnut",
        data: {
          labels: data.labels,
          datasets: [
            {
              data: data.total_kwh,
              backgroundColor: palette,
              borderColor: "#ffffff",
              borderWidth: 2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "62%",
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 12, padding: 12 } },
            tooltip: {
              backgroundColor: INDUSMART_COLORS.navy,
              callbacks: {
                label: (ctx) => `${ctx.label}: ${Number(ctx.raw).toLocaleString()} kWh`,
              },
            },
          },
        },
      });
    } else {
      new Chart(canvas.getContext("2d"), {
        type: "bar",
        data: {
          labels: data.labels,
          datasets: [
            {
              label: "Energy Intensity (kWh / unit)",
              data: data.kwh_per_unit,
              backgroundColor: palette,
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: INDUSMART_COLORS.navy,
              callbacks: {
                label: (ctx) => `${Number(ctx.raw).toFixed(3)} kWh / unit`,
              },
            },
          },
          scales: {
            x: { grid: { display: false } },
            y: {
              beginAtZero: true,
              grid: { color: INDUSMART_COLORS.grid },
              title: { display: true, text: "kWh / Unit" },
            },
          },
        },
      });
    }
  } catch (err) {
    showChartError(canvasId, "Unable to load production unit breakdown.");
  }
}

/**
 * Production output vs energy scatter plot
 */
async function loadProductionScatterChart(canvasId, unit = "") {
  if (typeof Chart === "undefined") return;
  configureChartDefaults();
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  try {
    const params = unit ? `?unit=${encodeURIComponent(unit)}` : "";
    const data = await fetchJson(`/api/production-scatter${params}`);
    const normalPts = data.points.filter((p) => !p.is_anomaly);
    const anomPts = data.points.filter((p) => p.is_anomaly);

    new Chart(canvas.getContext("2d"), {
      type: "scatter",
      data: {
        datasets: [
          {
            label: "Normal Operations",
            data: normalPts,
            backgroundColor: "rgba(13, 148, 136, 0.65)",
            borderColor: INDUSMART_COLORS.teal,
            pointRadius: 4.5,
          },
          {
            label: "Flagged Anomaly",
            data: anomPts,
            backgroundColor: "rgba(220, 38, 38, 0.8)",
            borderColor: INDUSMART_COLORS.danger,
            pointRadius: 6,
            pointStyle: "triangle",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "top", align: "end" },
          tooltip: {
            backgroundColor: INDUSMART_COLORS.navy,
            callbacks: {
              label: (ctx) => {
                const p = ctx.raw;
                return `${p.unit} (${p.date}): ${p.x} units → ${p.y} kWh (${p.intensity} kWh/u)`;
              },
            },
          },
        },
        scales: {
          x: {
            title: { display: true, text: "Production Output (units)" },
            grid: { color: INDUSMART_COLORS.grid },
          },
          y: {
            title: { display: true, text: "Energy Consumption (kWh)" },
            grid: { color: INDUSMART_COLORS.grid },
          },
        },
      },
    });
  } catch (err) {
    showChartError(canvasId, "Unable to load production scatter chart.");
  }
}

/**
 * Energy intensity trend over time (Production Analysis page)
 */
async function loadIntensityTrendChart(canvasId, unit = "") {
  if (typeof Chart === "undefined") return;
  configureChartDefaults();
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;

  try {
    const params = new URLSearchParams({ granularity: "weekly" });
    if (unit) params.set("unit", unit);
    const data = await fetchJson(`/api/consumption-trends?${params.toString()}`);

    new Chart(canvas.getContext("2d"), {
      type: "line",
      data: {
        labels: data.labels,
        datasets: [
          {
            label: "Energy per Unit (kWh / unit)",
            data: data.intensity,
            borderColor: INDUSMART_COLORS.navy,
            backgroundColor: "rgba(15, 30, 54, 0.08)",
            borderWidth: 2.4,
            fill: true,
            tension: 0.3,
            pointRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "top", align: "end" },
          tooltip: { backgroundColor: INDUSMART_COLORS.navy },
        },
        scales: {
          x: { grid: { display: false } },
          y: {
            grid: { color: INDUSMART_COLORS.grid },
            title: { display: true, text: "kWh / Unit" },
          },
        },
      },
    });
  } catch (err) {
    showChartError(canvasId, "Unable to load efficiency trend chart.");
  }
}

/**
 * Prediction evaluation chart: Actual vs Predicted + Feature Importance
 */
async function loadPredictionEvaluationCharts(actualPredId, importanceId) {
  if (typeof Chart === "undefined") return;
  configureChartDefaults();
  try {
    const metrics = await fetchJson("/api/model-metrics");
    const pm = metrics.prediction_model;

    const apCanvas = document.getElementById(actualPredId);
    if (apCanvas && pm.actual_vs_predicted_sample) {
      const labels = pm.actual_vs_predicted_sample.map((_, i) => `#${i + 1}`);
      const actual = pm.actual_vs_predicted_sample.map((x) => x.actual);
      const predicted = pm.actual_vs_predicted_sample.map((x) => x.predicted);

      new Chart(apCanvas.getContext("2d"), {
        type: "line",
        data: {
          labels,
          datasets: [
            {
              label: "Actual (Simulated Test kWh)",
              data: actual,
              borderColor: INDUSMART_COLORS.navy,
              borderWidth: 2,
              pointRadius: 2.5,
              tension: 0.2,
            },
            {
              label: "Random Forest Predicted (kWh)",
              data: predicted,
              borderColor: INDUSMART_COLORS.teal,
              borderDash: [5, 4],
              borderWidth: 2.2,
              pointRadius: 2.5,
              tension: 0.2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "top", align: "end" },
            tooltip: { backgroundColor: INDUSMART_COLORS.navy },
          },
          scales: {
            x: { grid: { display: false } },
            y: { grid: { color: INDUSMART_COLORS.grid }, title: { display: true, text: "kWh" } },
          },
        },
      });
    }

    const fiCanvas = document.getElementById(importanceId);
    if (fiCanvas && pm.feature_importances) {
      const featLabels = Object.keys(pm.feature_importances).map((k) => k.replace(/_/g, " "));
      const featVals = Object.values(pm.feature_importances).map((v) => +(v * 100).toFixed(1));

      new Chart(fiCanvas.getContext("2d"), {
        type: "bar",
        data: {
          labels: featLabels,
          datasets: [
            {
              label: "Feature Importance (%)",
              data: featVals,
              backgroundColor: [
                "#0D9488",
                "#0F1E36",
                "#14B8A6",
                "#27446D",
                "#64748B",
              ],
              borderRadius: 6,
            },
          ],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              backgroundColor: INDUSMART_COLORS.navy,
              callbacks: { label: (ctx) => `${ctx.raw}% relative importance` },
            },
          },
          scales: {
            x: { grid: { color: INDUSMART_COLORS.grid }, title: { display: true, text: "%" } },
            y: { grid: { display: false } },
          },
        },
      });
    }
  } catch (err) {
    showChartError(actualPredId, "Unable to load model metrics charts.");
  }
}
