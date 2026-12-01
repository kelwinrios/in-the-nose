import csv
import glob
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone

OUTPUT_FILE = "catalog.json"
HISTORY_FILE = "price_history.json"
MIN_BOTTLE_ML = 30  # Strictly exclude decants/samples under 30ml

AFFILIATE_CONFIG = {
    "aromatrail": {
        "name": "Aromatrail",
        "domain": "aromatrail.com",
        "is_affiliate": True,
        "badge": "Fastest Shipping • Partner",
        "url_template": "https://www.aromatrail.com?sca_ref=9827951.AhP9px18gIFX",
        "shopify": True,
    },
    "olfactoryfactory": {
        "name": "Olfactory Factory LLC",
        "domain": "olfactoryfactoryllc.com",
        "is_affiliate": True,
        "badge": "Partner Link",
        "url_template": "https://www.olfactoryfactoryllc.com/kelwinrios",
        "shopify": True,
    },
    "hdys": {
        "name": "HDYS Parfums",
        "domain": "parfums-hdys.myshopify.com",
        "is_affiliate": True,
        "badge": "Partner Discount",
        "url_template": "https://parfums-hdys.myshopify.com?ref=kelwin_rios",
        "shopify": True,
    },
    "mystic": {
        "name": "Mystic Perfume",
        "domain": "mysticperfume.com",
        "is_affiliate": True,
        "badge": "Partner Link",
        "url_template": "https://mysticperfume.com/kelwinrios",
        "shopify": True,
    },
    "perfumespot": {
        "name": "The Perfume Spot",
        "domain": "theperfumespot.com",
        "is_affiliate": True,
        "badge": "CJ Affiliate Deal",
        "url_template": "https://www.jdoqocy.com/click-101227765-15735425",
        "shopify": False,
    },
    "jomashop": {
        "name": "Jomashop",
        "domain": "jomashop.com",
        "is_affiliate": True,
        "badge": "CJ Affiliate Deal",
        "url_template": "https://www.dpbolvw.net/click-101227765-15095646",
        "shopify": False,
    },
    "fragranceshop": {
        "name": "FragranceShop",
        "domain": "fragranceshop.com",
        "is_affiliate": True,
        "badge": "CJ Affiliate Deal",
        "url_template": "https://www.tkqlhce.com/s-101227765-16942205",
        "shopify": False,
    },
    "argos": {
        "name": "Argos Fragrances",
        "domain": "buyargos.com",
        "is_affiliate": True,
        "badge": "10% Off Link",
        "url_template": "https://refrr.app/Vkp3BS0dTM/92064",
        "shopify": True,
    },
    "fragrancebuy": {
        "name": "Fragrancebuy",
        "domain": "fragrancebuy.ca",
        "is_affiliate": True,
        "badge": "$5 CAD Off First Order",
        "url_template": "http://share.fragbuy.ca/Tf6DOdou?smile_ref=eyJzbWlsZV9zb3VyY2UiOiJzbWlsZV91aSIsInNtaWxlX21lZGl1bSI6IiIsInNtaWxlX2NhbXBhaWduIjoicmVmZXJyYWxfcHJvZ3JhbSIsInNtaWxlX2N1c3RvbWVyX2lkIjoxODcyMTgxODE2fQ%3D%3D",
        "shopify": True,
    },
    "perfumeonline": {
        "name": "PerfumeOnline",
        "domain": "perfumeonline.ca",
        "is_affiliate": True,
        "badge": "$5 Off First Order",
        "url_template": "https://i.refs.cc/t2UzW4DC?smile_ref=eyJzbWlsZV9zb3VyY2UiOiJzbWlsZV91aSIsInNtaWxlX21lZGl1bSI6IiIsInNtaWxlX2NhbXBhaWduIjoicmVmZXJyYWxfcHJvZ3JhbSIsInNtaWxlX2N1c3RvbWVyX2lkIjoxODc5NzQ2MDYzfQ%3D%3D",
        "shopify": True,
    },
    "aura": {
        "name": "Aura Fragrance",
        "domain": "aurafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted Grey-Market",
        "url_template": "https://www.aurafragrance.com",
        "shopify": True,
    },
    "venba": {
        "name": "Venba Fragrance",
        "domain": "venbafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted Niche Discounter",
        "url_template": "https://www.venbafragrance.com",
        "shopify": True,
    },
    "nevaeh": {
        "name": "Fragrance Nevaeh",
        "domain": "fragrance-nevaeh.com",
        "is_affiliate": False,
        "badge": "Vetted Boutique",
        "url_template": "https://fragrance-nevaeh.com",
        "shopify": True,
    },
    "fragrancelord": {
        "name": "FragranceLord",
        "domain": "fragrancelord.com",
        "is_affiliate": False,
        "badge": "Vetted Discounter",
        "url_template": "https://fragrancelord.com",
        "shopify": True,
    },
    "fragflex": {
        "name": "FragFlex",
        "domain": "fragflex.com",
        "is_affiliate": False,
        "badge": "Vetted Discounter",
        "url_template": "https://fragflex.com",
        "shopify": True,
    },
    "ediscount": {
        "name": "EdiscountPerfumes",
        "domain": "ediscountperfumes.com",
        "is_affiliate": False,
        "badge": "Vetted Discounter",
        "url_template": "https://ediscountperfumes.com",
        "shopify": False,
    },
    "scentsangel": {
        "name": "ScentsAngel",
        "domain": "scentsangel.com",
        "is_affiliate": False,
        "badge": "Vetted Niche Store",
        "url_template": "https://www.scentsangel.com",
        "shopify": True,
    },
    "maxaroma": {
        "name": "MaxAroma",
        "domain": "maxaroma.com",
        "is_affiliate": False,
        "badge": "Vetted Luxury Discounter",
        "url_template": "https://www.maxaroma.com",
        "shopify": False,
    },
    "fragrancecom": {
        "name": "Fragrance.com",
        "domain": "fragrance.com",
        "is_affiliate": False,
        "badge": "Vetted Discounter",
        "url_template": "https://www.fragrance.com",
        "shopify": False,
    },
}

NICHE_BRANDS = {
    "creed", "parfums de marly", "maison francis kurkdjian", "mfk", "initio",
    "nishane", "xerjoff", "amouage", "byredo", "le labo", "kilian", "argos",
    "roja", "clive christian", "memo paris", "pdm", "mancera", "montale",
    "bdk parfums", "ex nihilo", "frederic malle", "penhaligon's", "tiziana terenzi"
}

HIGH_END_BRANDS = {
    "tom ford", "louis vuitton", "chanel", "guerlain", "celine", "ysl",
    "yves saint laurent", "dior", "christian dior"
}


def extract_size_ml(text: str) -> int:
    """Extracts bottle volume in ml from title or variant name."""
    t = text.lower()
    ml_match = re.search(r"(\d+(?:\.\d+)?)\s*ml\b", t)
    if ml_match:
        val = int(round(float(ml_match.group(1))))
        if 1 <= val <= 500:
            return val
    oz_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:fl\.?\s*)?oz\b", t)
    if oz_match:
        oz = float(oz_match.group(1))
        mapping = {
            0.17: 5, 0.27: 8, 0.33: 10, 0.34: 10, 0.5: 15,
            1.0: 30, 1.7: 50, 2.0: 60, 2.5: 75, 3.0: 90,
            3.3: 100, 3.4: 100, 4.2: 125, 5.0: 150, 6.7: 200, 6.8: 200
        }
        for k, v in mapping.items():
            if abs(oz - k) <= 0.08:
                return v
        return int(round(oz * 29.57))
    return 100


def normalize_title(raw_title: str, vendor: str = ""):
    """Normalizes product titles so identical fragrances merge across stores."""
    clean = re.sub(r"\(.*?\)|\[.*?\]", " ", raw_title)
    clean = re.sub(
        r"\b(\d+(?:\.\d+)?\s*(?:ml|fl\.?\s*oz|oz)|decant|sample|travel\s*spray|vial|tester|new in box|nib|sealed|spray|for men|for women|unisex|by\s+" + re.escape(vendor) + r")\b",
        " ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"\s+", " ", clean).strip(" -–—|")
    slug = re.sub(r"[^a-z0-9]+", "-", f"{vendor.lower()}-{clean.lower()}").strip("-")
    return clean or raw_title, slug


def classify_tier(house: str) -> str:
    h = house.lower().strip()
    if any(b in h for b in NICHE_BRANDS):
        return "Niche"
    if any(b in h for b in HIGH_END_BRANDS):
        return "High-End Designer"
    return "Designer"


def fetch_shopify_store(store_key: str, cfg: dict):
    """Fetches active in-stock full bottles (>= 30ml) from Shopify /products.json endpoints."""
    items = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; InTheNoseCatalogSync/1.0)"}
    for page in range(1, 15):
        url = f"https://{cfg['domain']}/products.json?limit=250&page={page}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            print(f"[{cfg['name']}] Page {page} stopped: {exc}")
            break

        products = data.get("products", [])
        if not products:
            break

        for prod in products:
            title = prod.get("title", "").strip()
            vendor = prod.get("vendor", "").strip() or "Fragrance House"
            handle = prod.get("handle", "")
            tags = [t.strip() for t in prod.get("tags", []) if isinstance(t, str)]

            if any(skip in title.lower() for skip in ["sample", "decant", "vial", "gift card", "empty bottle", "atomizer case"]):
                continue

            for var in prod.get("variants", []):
                if not var.get("available", False):
                    continue
                try:
                    price = float(var.get("price", 0))
                    compare_at = float(var.get("compare_at_price") or 0)
                except ValueError:
                    continue

                var_title = var.get("title", "")
                combined_text = f"{title} {var_title}"

                if any(skip in var_title.lower() for skip in ["sample", "decant", "vial", "travel"]):
                    continue

                size_ml = extract_size_ml(combined_text)
                if size_ml < MIN_BOTTLE_ML:
                    continue

                if price < 25 or price > 1500:
                    continue

                is_tester = "tester" in combined_text.lower()
                clean_name, slug = normalize_title(title, vendor)

                product_url = f"https://{cfg['domain']}/products/{handle}"
                if cfg["is_affiliate"]:
                    base = cfg["url_template"]
                    if "?" in base and ("sca_ref=" in base or "ref=" in base):
                        ref_query = base.split("?", 1)[1]
                        product_url = f"https://{cfg['domain']}/products/{handle}?{ref_query}"
                    else:
                        product_url = base

                items.append({
                    "slug": slug,
                    "name": clean_name,
                    "house": vendor,
                    "tier": classify_tier(vendor),
                    "notes": tags[:4] if tags else ["Verified Stock"],
                    "size_ml": size_ml,
                    "is_tester": is_tester,
                    "retail": round(compare_at) if compare_at > price else round(price * 1.32),
                    "offer": {
                        "store": cfg["name"],
                        "price": round(price, 2),
                        "isAffiliate": cfg["is_affiliate"],
                        "badge": cfg["badge"],
                        "url": product_url,
                    },
                })
        time.sleep(0.5)
    print(f"[{cfg['name']}] Collected {len(items)} active full-bottle variants (>= {MIN_BOTTLE_ML}ml)")
    return items


def load_cj_feeds():
    """Parses optional CJ Affiliate CSV product feeds dropped into feeds/."""
    items = []
    for path in glob.glob("feeds/*.csv"):
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                title = (row.get("NAME") or row.get("Title") or row.get("PRODUCT_NAME") or "").strip()
                brand = (row.get("MANUFACTURER") or row.get("BRAND") or "Designer").strip()
                buy_url = (row.get("BUYURL") or row.get("LINK") or "").strip()
                try:
                    price = float(row.get("PRICE") or row.get("SALEPRICE") or 0)
                    retail = float(row.get("RETAILPRICE") or 0)
                except ValueError:
                    continue
                if not title or not buy_url or price < 25:
                    continue
                if any(skip in title.lower() for skip in ["sample", "decant", "vial"]):
                    continue

                size_ml = extract_size_ml(title)
                if size_ml < MIN_BOTTLE_ML:
                    continue

                store_name = "Jomashop" if "jomashop" in buy_url.lower() else (
                    "The Perfume Spot" if "perfumespot" in buy_url.lower() else "FragranceShop"
                )
                is_tester = "tester" in title.lower()
                clean_name, slug = normalize_title(title, brand)

                items.append({
                    "slug": slug,
                    "name": clean_name,
                    "house": brand,
                    "tier": classify_tier(brand),
                    "notes": ["CJ Verified Feed"],
                    "size_ml": size_ml,
                    "is_tester": is_tester,
                    "retail": round(retail) if retail > price else round(price * 1.35),
                    "offer": {
                        "store": store_name,
                        "price": round(price, 2),
                        "isAffiliate": True,
                        "badge": "CJ Affiliate Deal",
                        "url": buy_url,
                    },
                })
    return items


def build_catalog():
    history = {}
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            history = json.load(f)

    raw_entries = []
    for key, cfg in AFFILIATE_CONFIG.items():
        if cfg.get("shopify"):
            raw_entries.extend(fetch_shopify_store(key, cfg))
    raw_entries.extend(load_cj_feeds())

    grouped = {}
    for entry in raw_entries:
        if entry["size_ml"] < MIN_BOTTLE_ML:
            continue
        slug = entry["slug"]
        if slug not in grouped:
            grouped[slug] = {
                "id": slug,
                "name": entry["name"],
                "house": entry["house"],
                "tier": entry["tier"],
                "vibe": "Signature / Versatile",
                "notes": entry["notes"],
                "sizes_map": {},
            }

        size_key = f"{entry['size_ml']}_{'tester' if entry['is_tester'] else 'retail'}"
        size_label = f"{entry['size_ml']}ml Tester" if entry["is_tester"] else f"{entry['size_ml']}ml"

        if size_key not in grouped[slug]["sizes_map"]:
            grouped[slug]["sizes_map"][size_key] = {
                "ml": entry["size_ml"],
                "label": size_label,
                "isTester": entry["is_tester"],
                "retail": entry["retail"],
                "offers_by_store": {},
            }

        s_bucket = grouped[slug]["sizes_map"][size_key]
        s_bucket["retail"] = max(s_bucket["retail"], entry["retail"])
        store = entry["offer"]["store"]
        if store not in s_bucket["offers_by_store"] or entry["offer"]["price"] < s_bucket["offers_by_store"][store]["price"]:
            s_bucket["offers_by_store"][store] = entry["offer"]

    final_fragrances = []
    for slug, frag in grouped.items():
        sizes_list = []
        # Sort standard retail full bottles first, largest size first (100ml/125ml before 50ml/30ml)
        sorted_sizes = sorted(
            frag["sizes_map"].items(),
            key=lambda x: (x[1]["isTester"], -x[1]["ml"])
        )
        for s_key, s_data in sorted_sizes:
            offers = sorted(s_data["offers_by_store"].values(), key=lambda o: o["price"])
            if not offers:
                continue

            low_now = offers[0]["price"]
            high_now = offers[-1]["price"]
            hist_key = f"{slug}:{s_key}"
            prev = history.get(hist_key, {"low": low_now, "high": high_now, "avg": round((low_now + high_now) / 2, 2), "samples": 1})

            samples = min(prev["samples"] + 1, 180)
            rolling_avg = round(((prev["avg"] * (samples - 1)) + low_now) / samples, 2)
            hist_low = min(prev["low"], low_now)
            hist_high = max(prev["high"], high_now)
            history[hist_key] = {"low": hist_low, "high": hist_high, "avg": rolling_avg, "samples": samples}

            sizes_list.append({
                "ml": s_data["ml"],
                "label": s_data["label"],
                "isTester": s_data["isTester"],
                "retail": s_data["retail"],
                "histLow": hist_low,
                "histHigh": hist_high,
                "rollingAvg": rolling_avg,
                "offers": offers,
            })

        if sizes_list:
            final_fragrances.append({
                "id": frag["id"],
                "name": frag["name"],
                "house": frag["house"],
                "tier": frag["tier"],
                "vibe": frag["vibe"],
                "notes": frag["notes"],
                "sizes": sizes_list,
            })

    final_fragrances.sort(key=lambda f: (-max(len(s["offers"]) for s in f["sizes"]), f["house"], f["name"]))

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "totalFragrances": len(final_fragrances),
        "fragrances": final_fragrances,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))

    print(f"Saved {len(final_fragrances)} normalized fragrances to {OUTPUT_FILE}")


if __name__ == "__main__":
    build_catalog()
