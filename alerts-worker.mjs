const base64url = bytes => btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
const utf8 = new TextEncoder();
const slugPattern = /^[a-z0-9-]{1,160}$/;
const sizePattern = /^\d{1,4}(?:\.\d{1,2})?-(?:retail|tester)$/;
const maxTargets = 30;
const maxBodyBytes = 16384;

function pushEndpoint(raw) {
  try {
    const url = new URL(raw);
    const { hostname } = url;
    if (url.protocol !== "https:" || url.port || url.username || url.password || url.hash || raw.length > 4096) return null;
    if (hostname === "fcm.googleapis.com" && url.pathname.startsWith("/fcm/send/")) return url;
    if (hostname === "updates.push.services.mozilla.com" && url.pathname.startsWith("/wpush/")) return url;
    if (hostname.endsWith(".push.apple.com") && url.pathname.startsWith("/")) return url;
    if (hostname.endsWith(".notify.windows.com") && url.pathname.startsWith("/")) return url;
  } catch {}
  return null;
}

async function jsonBody(request) {
  const reader = request.body?.getReader();
  if (!reader) throw new Error("Request body required");
  const decoder = new TextDecoder();
  let bytes = 0;
  let body = "";
  while (true) {
    const chunk = await reader.read();
    if (chunk.done) break;
    bytes += chunk.value.byteLength;
    if (bytes > maxBodyBytes) {
      await reader.cancel();
      throw new Error("Request too large");
    }
    body += decoder.decode(chunk.value, { stream: true });
  }
  return JSON.parse(body + decoder.decode());
}

export async function handleAlertRequest(request, env) {
  const reply = (body, status = 200) => Response.json(body, { status, headers: { "cache-control": "no-store" } });
  const url = new URL(request.url);
  if (request.method === "GET") return reply({
    publicKey: env.PRICE_ALERT_VAPID_JWK && env.PRICE_ALERTS ? env.PRICE_ALERT_VAPID_PUBLIC : null
  });
  if (request.method !== "PUT") return reply({ error: "Method not allowed" }, 405);
  if (request.headers.get("origin") !== url.origin) return reply({ error: "Origin not allowed" }, 403);
  if (!env.PRICE_ALERT_VAPID_JWK || !env.PRICE_ALERTS) return reply({ error: "Push alerts unavailable" }, 503);
  const token = request.headers.get("authorization")?.match(/^Bearer ([a-f0-9]{64})$/)?.[1];
  if (!token) return reply({ error: "Alert token required" }, 401);
  const tokenHash = base64url(new Uint8Array(await crypto.subtle.digest("SHA-256", utf8.encode(token))));
  let body;
  try { body = await jsonBody(request); } catch { return reply({ error: "Invalid request" }, 400); }
  if (!Array.isArray(body?.targets) || body.targets.length > maxTargets) return reply({ error: "Invalid targets" }, 400);
  if (!body.targets.length) {
    await env.PRICE_ALERTS.prepare("DELETE FROM price_alert_subscriptions WHERE token_hash = ?").bind(tokenHash).run();
    return reply({ saved: true });
  }
  const endpoint = pushEndpoint(body.endpoint);
  if (!endpoint) return reply({ error: "Unsupported push service" }, 400);
  const targets = new Map();
  for (const target of body.targets) {
    if (!slugPattern.test(target?.id) || !sizePattern.test(target?.size) ||
        !Number.isFinite(target?.target) || target.target <= 0 || target.target > 99999) {
      return reply({ error: "Invalid target" }, 400);
    }
    targets.set(`${target.id}:${target.size}`, { target: target.target, reached: false });
  }
  const old = await env.PRICE_ALERTS.prepare("SELECT endpoint, targets FROM price_alert_subscriptions WHERE token_hash = ?").bind(tokenHash).first();
  if (old?.endpoint === endpoint.href) {
    const previous = JSON.parse(old.targets);
    for (const [key, value] of targets) {
      if (previous[key]?.target === value.target) value.reached = previous[key].reached;
    }
  }
  await env.PRICE_ALERTS.prepare(`INSERT INTO price_alert_subscriptions (token_hash, endpoint, targets, revision)
    VALUES (?, ?, ?, ?) ON CONFLICT(token_hash) DO UPDATE SET
    endpoint=excluded.endpoint, targets=excluded.targets, revision=excluded.revision, last_checked=0`)
    .bind(tokenHash, endpoint.href, JSON.stringify(Object.fromEntries(targets)), crypto.randomUUID()).run();
  return reply({ saved: true });
}

async function authorization(key, publicKey, audience) {
  const header = base64url(utf8.encode(JSON.stringify({ typ: "JWT", alg: "ES256" })));
  const claims = base64url(utf8.encode(JSON.stringify({
    aud: audience, exp: Math.floor(Date.now() / 1000) + 3600, sub: "https://inthenose.co/",
  })));
  const content = header + "." + claims;
  const signature = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, utf8.encode(content));
  return `vapid t=${content}.${base64url(new Uint8Array(signature))}, k=${publicKey}`;
}

export async function runPriceAlerts(env) {
  if (!env.PRICE_ALERT_VAPID_JWK || !env.PRICE_ALERTS) return;
  const { results: subscriptions } = await env.PRICE_ALERTS.prepare(
    "SELECT token_hash, endpoint, targets, revision FROM price_alert_subscriptions ORDER BY last_checked LIMIT 25"
  ).all();
  if (!subscriptions.length) return;
  const response = await env.ASSETS.fetch("https://inthenose.co/shopping/alert-prices.json");
  if (!response.ok) throw new Error("Alert prices unavailable");
  const prices = await response.json();
  const key = await crypto.subtle.importKey("jwk", JSON.parse(env.PRICE_ALERT_VAPID_JWK),
    { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const tokens = new Map();
  const statements = [];
  for (const subscription of subscriptions) {
    const endpoint = pushEndpoint(subscription.endpoint);
    if (!endpoint) continue;
    const targets = JSON.parse(subscription.targets);
    const triggered = [];
    for (const [id, alert] of Object.entries(targets)) {
      const price = prices[id];
      if (!Number.isFinite(price) || price > alert.target) alert.reached = false;
      else if (!alert.reached) triggered.push(alert);
    }
    if (triggered.length) {
      try {
        if (!tokens.has(endpoint.origin)) {
          tokens.set(endpoint.origin, await authorization(key, env.PRICE_ALERT_VAPID_PUBLIC, endpoint.origin));
        }
        const result = await fetch(endpoint.href, { method: "POST", redirect: "error",
          headers: { TTL: "1800", Urgency: "normal", Authorization: tokens.get(endpoint.origin) },
          signal: AbortSignal.timeout(5000) });
        if (result.status === 404 || result.status === 410) {
          statements.push(env.PRICE_ALERTS.prepare("DELETE FROM price_alert_subscriptions WHERE token_hash = ? AND revision = ?")
            .bind(subscription.token_hash, subscription.revision));
          continue;
        }
        if (result.ok) for (const alert of triggered) alert.reached = true;
      } catch { /* Network failures retry on a later run. */ }
    }
    statements.push(env.PRICE_ALERTS.prepare("UPDATE price_alert_subscriptions SET targets = ?, last_checked = ? WHERE token_hash = ? AND revision = ?")
      .bind(JSON.stringify(targets), Date.now(), subscription.token_hash, subscription.revision));
  }
  if (statements.length) await env.PRICE_ALERTS.batch(statements);
}
