/* Official Treasury context only. This does not read or update signal scores. */
(async function () {
  const status = document.getElementById("treasury-status");
  const short = document.getElementById("treasury-3m");
  const medium = document.getElementById("treasury-2y");
  const DAY_MS = 86400000;
  const MAX_AGE_DAYS = 4;
  const dateMs = (s) => {
    if (typeof s !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return NaN;
    const ms = Date.parse(s + "T00:00:00Z");
    return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 10) === s ? ms : NaN;
  };
  const signed = (bps) => (bps > 0 ? "+" : "") + bps + " bp";
  try {
    const response = await fetch("data/treasury_yields.json", { cache: "no-store" });
    if (!response.ok) throw new Error("Missing snapshot");
    const { source, as_of, unit, yields } = await response.json();
    if (source !== "us_treasury_par_yield_curve" || unit !== "percent" || !yields ||
        !["3m", "2y", "5y", "10y"].every(k => Number.isFinite(yields[k]))) {
      throw new Error("Invalid Treasury rates");
    }
    const parts = Object.fromEntries(new Intl.DateTimeFormat("en-US", {
      timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"
    }).formatToParts(new Date()).map(({ type, value }) => [type, value]));
    const age = (dateMs(parts.year + "-" + parts.month + "-" + parts.day) - dateMs(as_of)) / DAY_MS;
    if (!Number.isFinite(age) || age < 0) throw new Error("Invalid observation date");
    short.textContent = "10Y − 3M: " + signed(Math.round((yields["10y"] - yields["3m"]) * 100));
    medium.textContent = "10Y − 2Y: " + signed(Math.round((yields["10y"] - yields["2y"]) * 100));
    status.textContent = "As of " + as_of + (age > MAX_AGE_DAYS
      ? " · Stale data (" + age + " calendar days old)" : " · U.S. Treasury");
  } catch {
    status.textContent = "Official Treasury data unavailable";
    short.textContent = "10Y − 3M: —";
    medium.textContent = "10Y − 2Y: —";
  }
})();
