/* Manual NQ scenario validation: no quotes, scoring, storage or order calls. */
function assessNqScenario(input, now, market, eventKnown) {
  const wait = (reason) => "Wait · " + reason;
  const { contract, side, confirm, invalidate, price, closed } = input;
  if (!/^NQ[HMUZ]\d{2}$/.test(contract.trim().toUpperCase()))
    return wait("enter a dated NQ contract such as NQH27");
  const level = (value) => Number(value) > 0 && Number.isSafeInteger(Number(value) * 4);
  if (!["up", "down"].includes(side) || ![confirm, invalidate, price].every(level))
    return wait("enter direction, confirmation, invalidation and close in 0.25-point increments");
  const c = Number(confirm), i = Number(invalidate), p = Number(price);
  const up = side === "up";
  if (up ? i >= c : i <= c)
    return wait("confirmation and invalidation levels conflict");
  const candleTime = new Date(closed);
  const minutesOld = (now - candleTime.getTime()) / 60000;
  if (!Number.isFinite(minutesOld) || minutesOld < 0 || minutesOld >= 30 ||
      candleTime.getMinutes() % 15 !== 0 || candleTime.getSeconds() !== 0) {
    return wait("enter a completed quarter-hour candle less than 30 minutes old");
  }
  if (up ? p <= i : p >= i) return "Invalidated · entered close reached the invalidation level";
  const hoursOld = (now - Date.parse(market.fetchedAt)) / 3600000;
  if (market.complete !== "true" || !Number.isFinite(hoursOld) || hoursOld < 0 || hoursOld > 96)
    return wait("market context is missing, incomplete or stale");
  if (!eventKnown) return wait("no verified upcoming event in the saved calendar");
  if (up ? p >= c : p <= c)
    return "Confirmation level met on the entered close · not a trade signal";
  return wait("entered close has not reached the confirmation level");
}

if (typeof module !== "undefined" && module.exports) module.exports = { assessNqScenario };

if (typeof document !== "undefined") {
  const form = document.getElementById("nq-plan-form");
  const status = document.getElementById("nq-plan-status");
  const eventStatus = document.getElementById("nq-plan-event");
  const market = document.getElementById("macro-market-status");
  const timeFormat = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Tehran",
    year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  let submitted = null;
  function refresh() {
    const now = Date.now();
    const next = Array.from(document.querySelectorAll("#macro-events [data-event-at]"))
      .find(node => Date.parse(node.dataset.eventAt) > now);
    eventStatus.textContent = next
      ? "Next selected event: " + next.dataset.eventLabel + " · " +
        timeFormat.format(new Date(next.dataset.eventAt)) + " Tehran"
      : "Next selected event: unavailable — saved schedule may have expired";
    if (submitted) status.textContent = assessNqScenario(submitted, now, market.dataset, Boolean(next));
  }
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submitted = Object.fromEntries(new FormData(form));
    refresh();
  });
  form.addEventListener("input", () => {
    submitted = null;
    status.textContent = "Wait · check the updated scenario";
  });
  form.querySelector('button[type="submit"]').disabled = false;
  refresh();
  setInterval(refresh, 15000);
}
