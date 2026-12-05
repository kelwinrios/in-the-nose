const detailBuckets = new Map();
let sampleIdentities = new Set();
let rawBottleIdentities = new Map();
let openingFragrance = 0;
const query = new URLSearchParams(location.search);
let requestedSampleId = null;

function fragrancePath(id, size) {
  return `/fragrance/${encodeURIComponent(id)}${size ? "?size=" + encodeURIComponent(size) : ""}`;
}

function bottleSizeKey(size) {
  return `${size.ml}-${size.isTester ? "tester" : "retail"}`;
}

function recordedJomashopCoupon(offer) {
  const coupon = offer.coupon;
  return offer.store === "Jomashop" && Number.isFinite(coupon?.price) &&
    coupon.price > 0 && coupon.price <= offer.price && typeof coupon.code === "string" &&
    /^[A-Z0-9_-]{2,32}$/.test(coupon.code) ? coupon : null;
}

function eligibleJomashopCoupon(offer) {
  return offer.stale ? null : recordedJomashopCoupon(offer);
}

function offerPrice(offer) {
  return recordedJomashopCoupon(offer)?.price ?? offer.price;
}

function compareOfferPrices(a, b) {
  return Number(!!a.stale) - Number(!!b.stale) || offerPrice(a) - offerPrice(b);
}

function jomashopCouponLabel(offer) {
  const coupon = recordedJomashopCoupon(offer);
  return coupon ? `<span class="block mt-1 text-xs font-bold text-hunter-700">${offer.stale ? "Last known after coupon" : "After coupon"} <span class="font-mono">${coupon.code}</span></span>` : "";
}

function checkedLabel(offer) {
  const date = Date.parse(offer.lastSeenAt);
  if (!Number.isFinite(date)) return "Check time unavailable";
  const minutes = Math.max(0, Math.floor((Date.now() - date) / 60000));
  if (minutes < 1) return "Checked just now";
  const [value, unit] = minutes < 60 ? [minutes, "minute"]
    : minutes < 1440 ? [Math.floor(minutes / 60), "hour"] : [Math.floor(minutes / 1440), "day"];
  return `Checked ${value} ${unit}${value === 1 ? "" : "s"} ago`;
}

function unpackShoppingIndex(index) {
  const identities = new Map();
  const rows = index.bottles.map(([id, name, house, tier, images, sizes, notes]) => {
    const canonical = normalizeCatalogListingId(id);
    if (!identities.has(canonical)) identities.set(canonical, []);
    identities.get(canonical).push(id);
    return {
      id, name, house, tier, images, notes,
      sizes: sizes.map(([ml, label, isTester, retail, histLow, histHigh, rollingAvg, offers]) => ({
        ml, label, isTester, retail, histLow, histHigh, rollingAvg,
        offers: offers.map(([store, price, flags, coupon]) => ({ store, price, coupon, isAffiliate: Boolean(flags & 1), stale: Boolean(flags & 2) })),
      })),
    };
  });
  return { identities, rows };
}

async function readShoppingIndex() {
  const response = await fetch("/shopping/index.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("Search index unavailable");
  return response.json();
}

async function fetchBottleDetails(id) {
  const ids = rawBottleIdentities.get(id);
  if (!ids) return fragrancesById.get(id);
  const items = await Promise.all(ids.map(async rawId => {
    const bucket = ([...rawId].reduce((sum, char, i) => sum + char.charCodeAt(0) * (i + 1), 0) % 64).toString(16).padStart(2, "0");
    if (!detailBuckets.has(bucket)) {
      detailBuckets.set(bucket, fetch(`/shopping/detail-${bucket}.json`, { cache: "no-cache" })
        .then(response => {
          if (!response.ok) throw new Error("Offers unavailable");
          return response.json();
        }).catch(error => {
          detailBuckets.delete(bucket);
          throw error;
        }));
    }
    return (await detailBuckets.get(bucket)).records[rawId]?.bottle;
  }));
  const result = sanitizeFragrances(items.filter(Boolean))[0];
  if (result) applyJomashopPrice(result, catalogJomashopSnapshot);
  return result;
}

async function openMatchingSamples(event, id, ml) {
  event?.stopPropagation();
  closeDetailModal();
  requestedSampleId = id;
  if (Number.isFinite(ml)) selectedDecantSizes.set(id, ml);
  document.getElementById("searchInput").value = "";
  document.getElementById("decantsAudience").value = "all";
  document.getElementById("decantHouseFilter").value = "all";
  document.getElementById("decantSizeFilter").value = "all";
  switchMainTab("decants");
  await ensureDecants();
  if (activeMainTab !== "decants" || requestedSampleId !== id) return;
  const match = document.querySelector(`[data-decant-id="${CSS.escape(id)}"] h3`);
  match?.focus({ preventScroll: true });
  (match || document.getElementById("tab-decants")).scrollIntoView({ block: "center" });
}

function openMatchingBottle(event, id) {
  event.stopPropagation();
  openDetailModal(id);
}

function openRequestedListing() {
  if (query.get("watchlist") === "1") toggleWatchlistOnly();
  const id = normalizeCatalogListingId(query.get("fragrance"));
  if (!id) return;
  const size = query.get("size") || "";
  if (size.endsWith("-sample") && sampleIdentities.has(id)) {
    openMatchingSamples(null, id, Number.parseFloat(size));
  } else if (fragrancesById.has(id)) {
    const index = fragrancesById.get(id).sizes.findIndex(item => bottleSizeKey(item) === size);
    openDetailModal(id, index < 0 ? null : index);
  }
}

const alertStorageKey = "itn_price_alerts";
function readPriceAlerts() {
  try {
    const parsed = JSON.parse(localStorage.getItem(alertStorageKey) || "[]");
    return Array.isArray(parsed) ? parsed.filter(alert => alert && typeof alert.id === "string" &&
      typeof alert.size === "string" && Number.isFinite(alert.target) && alert.target > 0)
      .map(alert => ({ ...alert, id: normalizeCatalogListingId(alert.id) })) : [];
  } catch { return []; }
}

function storePriceAlerts(alerts) {
  try {
    localStorage.setItem(alertStorageKey, JSON.stringify(alerts));
    return true;
  } catch { return false; }
}

const alertTokenKey = "itn_price_alert_token";
let pushUpdates = Promise.resolve();

function updateBackgroundAlerts() {
  pushUpdates = pushUpdates.catch(() => {}).then(syncBackgroundAlerts);
  return pushUpdates;
}

async function syncBackgroundAlerts() {
  const alerts = readPriceAlerts();
  let token = localStorage.getItem(alertTokenKey);
  if (!alerts.length && !token) return false;
  if (!navigator.serviceWorker || !("PushManager" in window) || Notification.permission !== "granted") return false;
  const registration = await navigator.serviceWorker.getRegistration();
  if (!registration?.active) return false;
  let subscription = await registration.pushManager.getSubscription();
  if (alerts.length && !subscription) {
    const config = await fetch("/api/price-alerts").then(response => response.json());
    if (!config.publicKey) return false;
    const key = atob(config.publicKey.replaceAll("-", "+").replaceAll("_", "/") + "=".repeat((4 - config.publicKey.length % 4) % 4));
    subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: Uint8Array.from(key, char => char.charCodeAt(0)),
    });
  }
  if (!token) {
    token = [...crypto.getRandomValues(new Uint8Array(32))].map(byte => byte.toString(16).padStart(2, "0")).join("");
    localStorage.setItem(alertTokenKey, token);
  }
  const response = await fetch("/api/price-alerts", {
    method: "PUT",
    headers: { "content-type": "application/json", authorization: "Bearer " + token },
    body: JSON.stringify({
      endpoint: subscription?.endpoint,
      targets: alerts.map(({ id, size, target }) => ({ id, size, target })),
    }),
  });
  if (!response.ok) throw new Error("Background alert sync failed");
  localStorage.setItem("itn_background_alerts", alerts.length ? "enabled" : "disabled");
  return alerts.length > 0;
}

function backgroundAlertsEnabled() {
  try { return localStorage.getItem("itn_background_alerts") === "enabled"; } catch { return false; }
}

function setupAlertForm(frag, size) {
  const form = document.getElementById("targetPriceForm");
  form.dataset.fragrance = frag.id;
  form.dataset.size = bottleSizeKey(size);
  const alert = readPriceAlerts().find(item => item.id === frag.id && item.size === form.dataset.size);
  form.elements.target.value = alert?.target ?? "";
  document.getElementById("removeTargetPrice").hidden = !alert;
  document.getElementById("targetPriceStatus").textContent = alert
    ? (alert.hit ? "Target reached at $" + alert.hit.toFixed(2) : "Target saved for this bottle size.")
    : "";
  document.getElementById("targetPriceDelivery").textContent = backgroundAlertsEnabled()
    ? "Background browser alerts are enabled on this device."
    : "Allow browser notifications to receive alerts when the tab is closed.";
}

async function saveTargetPrice(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const target = Number(form.elements.target.value);
  if (!Number.isFinite(target) || target <= 0) return;
  const { fragrance: id, size } = form.dataset;
  const alerts = readPriceAlerts().filter(alert => alert.id !== id || alert.size !== size);
  const status = document.getElementById("targetPriceStatus");
  if (alerts.length >= 30) {
    status.textContent = "You can save up to 30 targets on this device.";
    return;
  }
  alerts.push({ id, size, target, hit: null });
  if (!storePriceAlerts(alerts)) {
    status.textContent = "This browser could not save the target.";
    return;
  }
  window.trackSiteEvent?.("price_alert_saved", { fragrance_id: id, bottle_size: size });
  watchlist.add(id);
  try { localStorage.setItem("itn_watchlist", JSON.stringify([...watchlist])); } catch {}
  updateWatchlistBadge();
  updateModalWatchlistBtn();
  status.textContent = "Target saved for this bottle size.";
  document.getElementById("removeTargetPrice").hidden = false;
  if ("Notification" in window && Notification.permission === "default") {
    try { await Notification.requestPermission(); } catch {}
  }
  const enabled = await updateBackgroundAlerts().catch(() => false);
  document.getElementById("targetPriceDelivery").textContent = enabled
    ? "Background browser alerts are enabled on this device."
    : "This device will check targets while In The Nose is open.";
  evaluatePriceAlerts(fragrancesById);
}

async function deleteTargetPrice() {
  const form = document.getElementById("targetPriceForm");
  if (!storePriceAlerts(readPriceAlerts().filter(alert => alert.id !== form.dataset.fragrance || alert.size !== form.dataset.size))) return;
  form.elements.target.value = "";
  document.getElementById("removeTargetPrice").hidden = true;
  const status = document.getElementById("targetPriceStatus");
  status.textContent = "Target removed.";
  renderPriceAlerts();
  if (backgroundAlertsEnabled()) {
    try { await updateBackgroundAlerts(); }
    catch { status.textContent = "Removed on this device. Background alerts will update when the connection returns."; }
  }
}

function renderPriceAlerts() {
  const panel = document.getElementById("watchlistPriceAlerts");
  const hits = readPriceAlerts().filter(alert => alert.hit);
  panel.hidden = !hits.length;
  panel.innerHTML = hits.map(alert => {
    const frag = fragrancesById.get(alert.id);
    return `<a class="block underline" href="${escapeHTML(fragrancePath(alert.id, alert.size))}">${escapeHTML(frag?.name || alert.id)} · ${escapeHTML(alert.size.replace("-", " mL "))} reached $${Number(alert.hit).toFixed(2)}</a>`;
  }).join("");
}

async function notifyPriceAlert(frag, size, price) {
  if (backgroundAlertsEnabled() || !("Notification" in window) || Notification.permission !== "granted") return;
  const registration = await navigator.serviceWorker?.getRegistration();
  const url = fragrancePath(frag.id, bottleSizeKey(size));
  const options = { body: `${size.label} is now $${price.toFixed(2)}`, tag: `itn-${frag.id}-${bottleSizeKey(size)}`, data: { url } };
  if (registration?.active) await registration.showNotification(`${frag.name} reached your target`, options);
  else {
    const notification = new Notification(`${frag.name} reached your target`, options);
    notification.onclick = () => location.assign(url);
  }
}

function evaluatePriceAlerts(byId) {
  const alerts = readPriceAlerts();
  let changed = false;
  for (const alert of alerts) {
    const frag = byId.get(alert.id);
    const size = frag?.sizes.find(item => bottleSizeKey(item) === alert.size);
    if (!size) continue;
    const best = size.offers.find(offer => !offer.stale);
    const price = best ? offerPrice(best) : null;
    const hit = price !== null && price <= alert.target ? price : null;
    if (hit && !alert.hit) notifyPriceAlert(frag, size, hit).catch(() => {});
    if (hit !== alert.hit) {
      alert.hit = hit;
      changed = true;
    }
  }
  if (changed) storePriceAlerts(alerts);
  renderPriceAlerts();
}

let priceAlertPoll;
function startPriceAlertPolling() {
  if (priceAlertPoll) return;
  window.addEventListener("online", () => updateBackgroundAlerts().catch(() => {}));
  navigator.serviceWorker?.ready.then(() => {
    if (backgroundAlertsEnabled()) updateBackgroundAlerts().catch(() => {});
  });
  priceAlertPoll = setInterval(async () => {
    if (!readPriceAlerts().length) return;
    try {
      const { rows } = unpackShoppingIndex(await readShoppingIndex());
      evaluatePriceAlerts(new Map(sanitizeFragrances(rows).map(frag => [frag.id, frag])));
    } catch { /* Next check retries. */ }
  }, 5 * 60 * 1000);
}
