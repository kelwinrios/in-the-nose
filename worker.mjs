import { handleAlertRequest, runPriceAlerts } from "./alerts-worker.mjs";

const SITE = "https://inthenose.co";
const escape = value => String(value ?? "").replace(/[&<>"']/g, char =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
// IDs contain ASCII letters, digits and hyphens.
function bucketPath(slug) {
  const bucket = [...slug].reduce((sum, char, index) => sum + char.charCodeAt(0) * (index + 1), 0) % 64;
  return `/shopping/detail-${bucket.toString(16).padStart(2, "0")}.json`;
}
function https(value) {
  try { return new URL(value).protocol === "https:" ? value : ""; }
  catch { return ""; }
}

function offerLink(offer) {
  const product = https(offer.productUrl);
  const store = https(offer.url);
  if (!product || !store) return product || store;
  const a = new URL(store);
  const b = new URL(product);
  if (offer.store === "Jomashop" && a.hostname === "www.dpbolvw.net" &&
      a.pathname === "/click-101227765-17045057" && a.searchParams.get("url") === product) return store;
  const host = value => value.hostname.replace(/^www\./, "");
  const path = value => value.pathname.replace(/\/$/, "");
  return host(a) === host(b) && path(a) === path(b) &&
    [...b.searchParams].every(([key, value]) => a.searchParams.get(key) === value) ? store : product;
}

function renderPage(requestUrl, data, slug) {
  const bottle = data.bottle;
  const samples = (data.samples || []).flatMap(item => item.options);
  const variants = (bottle?.sizes || []).map(size => ({
    key: `${size.ml}-${size.isTester ? "tester" : "retail"}`, label: `${size.ml} mL${size.isTester ? " Tester" : ""}`,
    offers: size.offers,
  }));
  for (const ml of [...new Set(samples.map(offer => offer.ml))].sort((a, b) => a - b)) {
    variants.push({ key: `${ml}-sample`, label: `${ml} mL Sample`, offers: samples.filter(o => o.ml === ml) });
  }
  if (!variants.length) return null;
  const active = variants.find(variant => variant.key === requestUrl.searchParams.get("size")) || variants[0];
  const { name, house, images } = bottle || data.samples[0];
  const title = `${house} ${name}`;
  const path = `/fragrance/${slug}`;
  const canonical = SITE + path;
  const description = `Compare retailer prices for ${title}. Browse available bottle and sample sizes.`;
  const image = (images || []).map(https).find(url => url && !/placeholder|coming.?soon|no.?image/i.test(url));
  const appQuery = new URLSearchParams({ fragrance: slug, size: active.key });
  const firstSample = variants.find(variant => variant.key.endsWith("-sample"));
  const offers = active.offers.map(offer => {
    const coupon = offer.coupon;
    return offer.store === "Jomashop" && Number.isFinite(coupon?.price) &&
      coupon.price > 0 && coupon.price <= offer.price && typeof coupon.code === "string" &&
      /^[A-Z0-9_-]{2,32}$/.test(coupon.code)
      ? { ...offer, price: coupon.price, couponCode: coupon.code }
      : offer;
  }).sort((a, b) => Number(!!a.stale) - Number(!!b.stale) || a.price - b.price);
  const rows = offers.map(offer => {
    const destination = offerLink(offer);
    const checked = Date.parse(offer.lastSeenAt);
    const discount = offer.couponCode ? `<small>After coupon ${escape(offer.couponCode)}</small>` : "";
    return `<li><div><strong>${escape(offer.store)}</strong><small>${Number.isFinite(checked) ? `Checked ${escape(new Date(checked).toISOString().slice(0, 16).replace("T", " "))} UTC` : "Check time unavailable"}</small></div>
      <b>${Number.isFinite(offer.priceEur) ? "≈ " : ""}$${Number(offer.price).toFixed(2)}${Number.isFinite(offer.priceEur) ? ` <small>€${offer.priceEur.toFixed(2)}</small>` : ""}${discount}</b>
      ${destination ? `<a class="buy" data-analytics-retailer="${escape(offer.store)}" data-analytics-section="fragrance_page" href="${escape(destination)}" rel="noopener noreferrer${offer.isAffiliate && destination === offer.url ? " sponsored" : ""}">Go to Store</a>` : ""}</li>`;
  }).join("");
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>${escape(title)} | In The Nose</title><meta name="description" content="${escape(description)}">
    <script src="/analytics.js" defer></script>
    <link rel="canonical" href="${canonical}"><link rel="icon" href="/assets/in-the-nose-favicon.png">
    <meta property="og:title" content="${escape(title)}"><meta property="og:description" content="${escape(description)}">
    <meta property="og:url" content="${canonical}">${image ? `<meta property="og:image" content="${escape(image)}">` : ""}
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400..900;1,400..900&amp;display=swap">
    <style>
    *{box-sizing:border-box}body{margin:0;background:#f5f1e8;color:#271d16;font:16px "Playfair Display",Georgia,serif}
    header{background:#172b25;padding:16px 24px}header a{color:white;font-weight:900;text-decoration:none}
    main{max-width:900px;margin:auto;padding:28px 18px}h1{font-size:clamp(2rem,5vw,3.4rem);margin:4px 0 12px}
    h1,h2{font-weight:900}.hero{display:flex;gap:24px;align-items:center;flex-wrap:wrap}
    img{width:130px;height:150px;object-fit:contain;background:white;border-radius:10px;padding:8px}
    nav{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0}nav a,.buy{border-radius:8px;padding:9px 12px;border:1px solid #cbbca6;text-decoration:none;font-weight:700}
    a{color:#254536}nav [aria-current],.buy{background:#254536;color:white;border-color:#254536}
    ul{list-style:none;padding:0;margin:0}li{display:grid;grid-template-columns:minmax(100px,1fr) auto auto;gap:12px;align-items:center;background:#fffdf8;border:1px solid #ded4c4;border-radius:9px;margin:8px 0;padding:10px}small{display:block;font-size:.72rem;color:#52463c}.actions{display:flex;gap:18px;flex-wrap:wrap;margin-top:24px}
    @media(max-width:400px){li{gap:6px;font-size:.85rem}.buy{padding:8px}.hero img{width:84px;height:100px}}
    </style></head><body><header><a href="/">In The Nose</a></header><main>
    <div class="hero">${image ? `<img src="${escape(image)}" alt="${escape(title)}">` : ""}<div><h1>${escape(title)}</h1><p>Compare bottle and sample prices</p></div></div>
    <nav aria-label="Available sizes">${variants.map(variant => `<a href="${path}?size=${variant.key}"${variant === active ? ' aria-current="page"' : ""}>${escape(variant.label)}</a>`).join("")}</nav>
    ${firstSample && !active.key.endsWith("-sample") ? `<p><a href="${path}?size=${firstSample.key}#offers">View Samples &amp; Decants</a></p>` : ""}
    <h2 id="offers">${escape(active.label)} offers</h2><ul>${rows}</ul>
    <div class="actions"><a href="/?${escape(appQuery)}">Open in catalog</a></div>
    </main></body></html>`;
}

export default {
  async scheduled(_event, env) {
    await runPriceAlerts(env);
  },
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/price-alerts") return handleAlertRequest(request, env);
    const match = url.pathname.match(/^\/fragrance\/([a-z0-9-]{1,160})\/?$/);
    if (!match) return env.ASSETS.fetch(request);
    const slug = match[1];
    const redirects = await env.ASSETS.fetch(new URL("/shopping/redirects.json", url));
    const canonical = redirects.ok ? (await redirects.json())[slug] : null;
    if (canonical) return Response.redirect(new URL(`/fragrance/${canonical}${url.search}`, url), 301);
    const asset = await env.ASSETS.fetch(new URL(bucketPath(slug), url));
    if (!asset.ok) return new Response("Fragrance unavailable. Please try again.", { status: 503 });
    const data = (await asset.json()).records[slug];
    const html = data && renderPage(url, data, slug);
    return html
      ? new Response(html, { headers: { "content-type": "text/html; charset=utf-8" } })
      : new Response("Fragrance not found.", { status: 404 });
  },
};
