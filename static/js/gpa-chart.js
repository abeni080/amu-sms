/**
 * Render GPA & CGPA progression Chart.js graph from safe json_script data.
 * Compatible with strict CSP (no inline script execution required).
 */
document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("gpaTrendChart");
  const dataEl = document.getElementById("gpaChartData");
  if (!canvas || !dataEl || typeof window.Chart === "undefined") return;

  let payload;
  try {
    payload = JSON.parse(dataEl.textContent);
  } catch (err) {
    return;
  }
  if (!payload || !Array.isArray(payload.labels) || payload.labels.length === 0) return;

  new window.Chart(canvas, {
    type: "line",
    data: {
      labels: payload.labels,
      datasets: [
        {
          label: "Semester GPA",
          data: payload.gpa,
          borderColor: "#134074",
          backgroundColor: "rgba(19, 64, 116, 0.12)",
          borderWidth: 2.5,
          tension: 0.25,
          fill: false,
          pointRadius: 4,
        },
        {
          label: "Cumulative CGPA",
          data: payload.cgpa,
          borderColor: "#c89b3c",
          backgroundColor: "rgba(200, 155, 60, 0.15)",
          borderWidth: 2.5,
          tension: 0.25,
          fill: true,
          pointRadius: 4,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: {
          beginAtZero: true,
          suggestedMax: payload.max_gpa || 4.0,
          ticks: { stepSize: 0.5 },
        },
      },
      plugins: {
        legend: { position: "bottom" },
      },
    },
  });
});
