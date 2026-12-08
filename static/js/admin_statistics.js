document.addEventListener("DOMContentLoaded", function () {
  var el = document.getElementById("stats-chart-data");
  if (!el || typeof Chart === "undefined") return;
  var data = JSON.parse(el.textContent);
  var intTicks = { beginAtZero: true, ticks: { precision: 0 } };

  function draw(id, type, labels, datasets, yScale) {
    var canvas = document.getElementById(id);
    if (!canvas) return;
    new Chart(canvas, {
      type: type,
      data: { labels: labels, datasets: datasets },
      options: {
        responsive: true,
        plugins: { legend: { display: datasets.length > 1 } },
        scales: { y: yScale || intTicks },
      },
    });
  }

  draw("chart-daily", "line", data.daily.labels, [
    { label: "Assignments", data: data.daily.assignments, borderColor: "#0d6efd", tension: 0.2 },
    { label: "Evaluations", data: data.daily.evaluations, borderColor: "#198754", tension: 0.2 },
  ]);
  draw("chart-registrations", "line", data.registrations.labels, [
    { label: "New registrations", data: data.registrations.values, borderColor: "#6f42c1", tension: 0.2 },
  ]);
  draw("chart-category-counts", "bar", data.categoryCounts.labels, [
    { label: "Activities", data: data.categoryCounts.values, backgroundColor: "#0dcaf0" },
  ]);
  draw("chart-category-scores", "bar", data.categoryScores.labels, [
    { label: "Average score", data: data.categoryScores.values, backgroundColor: "#fd7e14" },
  ], { beginAtZero: true, max: 10 });
});