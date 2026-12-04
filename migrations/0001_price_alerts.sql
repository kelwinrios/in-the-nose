CREATE TABLE IF NOT EXISTS price_alert_subscriptions (
  token_hash TEXT PRIMARY KEY,
  endpoint TEXT NOT NULL,
  targets TEXT NOT NULL,
  revision TEXT NOT NULL,
  last_checked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS price_alert_last_checked ON price_alert_subscriptions(last_checked);
