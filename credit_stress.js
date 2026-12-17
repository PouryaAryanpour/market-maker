/* Quarterly, manually verified credit context. No signal or trade-score input. */
(async function () {
  const status = document.getElementById("credit-status");
  const fields = [document.getElementById("credit-delinquency"), document.getElementById("credit-standards")];
  const DAY = 86400000;
  const REVIEW_DAYS = 120; // Review policy, not an official release schedule.
  const day = value => {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return NaN;
    const time = Date.parse(value + "T00:00:00Z");
    return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value ? time : NaN;
  };
  const quarter = value => typeof value === "string" && /^\d{4}-Q[1-4]$/.test(value);
  const today = day(new Date().toISOString().slice(0, 10));
  const signed = n => (n > 0 ? "+" : "") + n.toFixed(2);
  const sources = [
    ["card_delinquency_flow", "year_over_year", 0, "90+ day credit-card delinquency flow (annualized balance share)", "NY Fed"],
    ["card_lending_standards", "previous_survey", -100, "Net banks tightening card standards", "Federal Reserve"]
  ];
  try {
    const response = await fetch("data/credit_stress.json", { cache: "no-store" });
    if (!response.ok) throw new Error("Missing snapshot");
    const data = await response.json();
    const verified = day(data.verified_on);
    if (data.schema_version !== 1 || data.update_mode !== "manual_verified_quarterly" ||
        !Number.isFinite(verified) || verified > today) throw new Error("Invalid snapshot");
    let available = 0, review = false;
    sources.forEach(([key, basis, min, label, source], i) => {
      const row = data.metrics?.[key], element = fields[i];
      const released = day(row?.release_date);
      const allowed = i === 0 ? "https://www.newyorkfed.org" : "https://www.federalreserve.gov";
      let url;
      try { url = new URL(row?.source_url); } catch { /* unavailable */ }
      if (!row || url?.origin !== allowed || !quarter(row.period) || !quarter(row.comparison_period) ||
          !Number.isFinite(released) || released > verified ||
          row.comparison_basis !== basis ||
          ![row.value_pct, row.comparison_pct].every(n => Number.isFinite(n) && n >= min && n <= 100) ||
          (i === 1 && (!quarter(row.series_period) || typeof row.survey !== "string"))) {
        element.textContent = label + ": unavailable";
        return;
      }
      const overdue = (today - released) / DAY > REVIEW_DAYS;
      review ||= overdue;
      available++;
      const period = i === 0 ? row.period : row.survey + " survey (covers approx. " + row.period + "; FRED " + row.series_period + ")";
      const prefix = label + ": " + (i === 1 && row.value_pct > 0 ? "+" : "") +
        row.value_pct.toFixed(2) + "% · " + period + " · vs " + row.comparison_period + " " +
        row.comparison_pct.toFixed(2) + "% (" + signed(row.value_pct - row.comparison_pct) + " pp)" +
        " · released " + row.release_date + (overdue ? " · review overdue" : "");
      element.textContent = prefix + " · ";
      // Fixed official origins; do not turn arbitrary JSON into links.
      const a = document.createElement("a");
      if (url.origin === allowed) {
        a.href = url.href;
        a.textContent = source;
        a.style.color = "inherit";
        element.append(a);
      }
    });
    status.textContent = "Quarterly · manually verified " + data.verified_on +
      (available === 2 ? "" : " · incomplete data") + (review ? " · historical snapshot; review needed" : "");
  } catch {
    status.textContent = "Credit stress snapshot unavailable";
    fields.forEach((element, i) => { element.textContent = sources[i][3] + ": unavailable"; });
  }
})();
