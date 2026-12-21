/* Dated, manually verified release schedule. Market context never drives verdicts. */
(() => {
  const BLS_JAN = "https://www.bls.gov/schedule/2027/01_sched_list.htm";
  const FED_JAN = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm";
  const events = [
    { at: "2027-01-08T13:30:00Z", label: "U.S. jobs report (December)", source: "BLS", url: BLS_JAN },
    { at: "2027-01-13T13:30:00Z", label: "U.S. CPI (December)", source: "BLS", url: BLS_JAN },
    { at: "2027-01-27T19:00:00Z", label: "FOMC statement (tentative)", source: "Federal Reserve", url: FED_JAN },
  ];
  const markets = [["dxy", "U.S. Dollar Index (DXY)"], ["vix", "VIX"], ["spx", "S&P 500"], ["oil", "WTI crude"]];
  const staleHours = 96;
  const tehran = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Tehran",
    year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  const upcoming = document.getElementById("macro-events");
  const status = document.getElementById("macro-market-status");
  const values = document.getElementById("macro-market-values");

  function line(text) {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }
  const now = Date.now();
  const next = events.filter(event => Date.parse(event.at) > now);
  upcoming.replaceChildren(...next.map(event => {
    const item = line(event.label + " · " + tehran.format(new Date(event.at)) + " · ");
    const link = document.createElement("a");
    item.dataset.eventAt = event.at;
    item.dataset.eventLabel = event.label;
    link.href = event.url;
    link.style.color = "inherit";
    link.textContent = event.source;
    item.append(link);
    return item;
  }));
  if (!next.length) upcoming.append(line("Saved schedule expired — no upcoming events. Update macro_context.js with verified BLS and Fed dates."));
  else if (Date.parse(next[0].at) - now < 14 * 86400000) upcoming.append(line("Schedule expiring soon — update macro_context.js with verified BLS and Fed dates."));

  return (async () => {
    try {
      const response = await fetch("market_history.json", { cache: "no-store" });
      if (!response.ok) throw new Error("Missing market snapshot");
      const data = await response.json();
      const fetched = typeof data.fetched_at === "string" ? Date.parse(data.fetched_at) : NaN;
      const hours = (Date.now() - fetched) / 3600000;
      if (data.source !== "tradingview" || !data.series || !Number.isFinite(hours) || hours < 0) {
        throw new Error("Invalid market snapshot");
      }
      const changes = markets.map(([key]) => data.series[key]?.chg_5d_pct);
      const available = changes.filter(Number.isFinite).length;
      const coverage = available === 4 ? "" : available ? " · Incomplete market data" : " · No usable market data";
      const stale = hours > staleHours ? " · Stale snapshot" : "";
      status.dataset.fetchedAt = data.fetched_at;
      status.dataset.complete = String(available === 4);
      status.textContent = "TradingView snapshot fetched " + tehran.format(new Date(fetched)) + " Tehran" + stale + coverage;
      values.replaceChildren(...markets.map(([, label], i) => {
        const change = changes[i];
        return line(label + ": " + (Number.isFinite(change)
          ? (change > 0 ? "+" : "") + change.toFixed(2) + "%" : "unavailable"));
      }));
    } catch {
      status.textContent = "Market snapshot unavailable";
      values.replaceChildren();
    }
  })();
})();
