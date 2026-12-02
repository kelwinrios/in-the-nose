import json
import os
import re
import time
import unicodedata
import urllib.request
from datetime import datetime, timezone

OUTPUT_FILE = "catalog.json"
HISTORY_FILE = "price_history.json"
MIN_BOTTLE_ML = 30
MAX_DECANT_ML = 15

AFFILIATE_CONFIG = {
    "aromatrail": {
        "name": "Aromatrail",
        "domain": "aromatrail.com",
        "is_affiliate": True,
        "badge": "Fastest Shipping • Partner",
        "url_template": "https://www.aromatrail.com?sca_ref=9827951.AhP9px18gIFX",
        "shopify": True,
        "currency": "USD",
    },
    "olfactoryfactory": {
        "name": "Olfactory Factory LLC",
        "domain": "olfactoryfactoryllc.com",
        "is_affiliate": True,
        "badge": "Partner Link",
        "url_template": "https://www.olfactoryfactoryllc.com/kelwinrios",
        "shopify": True,
        "currency": "USD",
    },
    "hdys": {
        "name": "HDYS Parfums",
        "domain": "parfums-hdys.myshopify.com",
        "is_affiliate": True,
        "badge": "Partner Discount",
        "url_template": "https://parfums-hdys.myshopify.com?ref=kelwin_rios",
        "shopify": True,
        "currency": "USD",
    },
    "fragflex": {
        "name": "FragFlex",
        "domain": "fragflex.com",
        "is_affiliate": True,
        "badge": "Partner Link",
        "url_template": "https://i.refs.cc/oexkeSxR",
        "shopify": True,
        "currency": "USD",
    },
    "argos": {
        "name": "Argos Fragrances",
        "domain": "buyargos.com",
        "is_affiliate": True,
        "badge": "10% Off Link",
        "url_template": "https://refrr.app/Vkp3BS0dTM/92064",
        "shopify": True,
        "currency": "USD",
    },
    "perfumeonline": {
        "name": "PerfumeOnline",
        "domain": "perfumeonline.ca",
        "is_affiliate": True,
        "badge": "$5 Off First Order (USD Conv.)",
        "url_template": "https://i.refs.cc/t2UzW4DC?smile_ref=eyJzbWlsZV9zb3VyY2UiOiJzbWlsZV91aSIsInNtaWxlX21lZGl1bSI6IiIsInNtaWxlX2NhbXBhaWduIjoicmVmZXJyYWxfcHJvZ3JhbSIsInNtaWxlX2N1c3RvbWVyX2lkIjoxODc5NzQ2MDYzfQ%3D%3D",
        "shopify": True,
        "currency": "CAD",
    },
    "aura": {
        "name": "Aura Fragrance",
        "domain": "aurafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted Grey-Market",
        "url_template": "https://www.aurafragrance.com",
        "shopify": True,
        "currency": "USD",
    },
    "venba": {
        "name": "Venba Fragrance",
        "domain": "venbafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted Niche Discounter",
        "url_template": "https://www.venbafragrance.com",
        "shopify": True,
        "currency": "USD",
    },
    "nevaeh": {
        "name": "Fragrance Nevaeh",
        "domain": "fragrance-nevaeh.com",
        "is_affiliate": False,
        "badge": "Vetted Boutique",
        "url_template": "https://fragrance-nevaeh.com",
        "shopify": True,
        "currency": "USD",
    },
    "fragrancelord": {
        "name": "FragranceLord",
        "domain": "fragrancelord.com",
        "is_affiliate": False,
        "badge": "Vetted Discounter",
        "url_template": "https://fragrancelord.com",
        "shopify": True,
        "currency": "USD",
    },
    "scentsangel": {
        "name": "ScentsAngel",
        "domain": "scentsangel.com",
        "is_affiliate": False,
        "badge": "Vetted Niche Store",
        "url_template": "https://www.scentsangel.com",
        "shopify": True,
        "currency": "USD",
    },
}

BRAND_ALIASES = {
    "pdm": "Parfums de Marly",
    "parfums de marly": "Parfums de Marly",
    "mfk": "Maison Francis Kurkdjian",
    "maison francis kurkdjian": "Maison Francis Kurkdjian",
    "ysl": "Yves Saint Laurent",
    "yves saint laurent": "Yves Saint Laurent",
    "christian dior": "Dior",
    "dior": "Dior",
    "kilian paris": "Kilian",
    "by kilian": "Kilian",
    "kilian": "Kilian",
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

STRICT_CONCENTRATION_RE = re.compile(
    r"\b(eau de parfum|edp|eau de toilette|edt|eau de cologne|edc|parfum|extrait|cologne|eau fraiche)\b",
    re.IGNORECASE,
)

DECANT_KEYWORDS = (
    "decant", "sample", "vial", "mini", "miniature", "splash", "dabber",
    "rollerball", "roll-on", "travel spray", "travel size", "atomizer"
)

NON_FRAGRANCE_EXCLUDE_TERMS = (
    # Apparel / clothing / textiles
    "cape", "tuxedo", "blazer", "jacket", "coat", "parka", "trench", "gown",
    "dress", "skirt", "trousers", "pants", "jeans", "shorts", "jumpsuit",
    "suit", "shirt", "blouse", "sweater", "cardigan", "hoodie", "pullover",
    "silk", "wool", "cashmere", "satin", "crepe", "denim", "linen", "velvet",
    "fleece", "nylon", "polyester", "cotton", "ladies", "womens", "women's",
    # Watches / eyewear / jewelry / accessories
    "watch", "watches", "automatic", "quartz", "chronograph", "dial", "strap",
    "bracelet", "sunglasses", "eyeglasses", "eyewear", "frame", "polarized",
    "handbag", "wallet", "tote", "crossbody", "backpack", "pouch", "clutch",
    "belt", "pen", "rollerball", "ballpoint", "fountain", "ring", "necklace",
    "earrings", "pendant", "cufflinks", "bangle", "shoe", "sneaker", "boot",
    "loafer", "sandal", "scarf", "tie", "hat", "cap",
    # Sets / skincare / haircare / bath / home
    "gift set", "set ", "lotion", "cream", "serum", "cleanser", "moisturizer",
    "sunscreen", "spf", "shampoo", "conditioner", "mask", "mascara",
    "lipstick", "lip gloss", "foundation", "concealer", "blush", "eyeshadow",
    "eyeliner", "nail", "deodorant", "aftershave", "after shave", "shower gel",
    "body wash", "body spray", "body mist", "hair mist", "candle", "diffuser",
    "soap", "powder", "balm", "oil", "empty", "case", "refill"
)


def get_cad_to_usd_rate() -> float:
    """Fetches live CAD -> USD exchange rate with a safe fallback."""
    fallback = 0.701
    try:
        req = urllib.request.Request(
            "https://open.er-api.com/v6/latest/CAD",
            headers={"User-Agent": "Mozilla/5.0 (compatible; InTheNoseCatalogSync/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        rate = float(((data.get("rates") or {}).get("USD")) or 0)
        if 0.55 <= rate <= 0.95:
            print(f"[FX] Live CAD -> USD rate: {rate:.4f}")
            return rate
    except Exception as exc:
        print(f"[FX] Live rate lookup failed ({exc}); using fallback {fallback}")
    return fallback


def strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(ch)
    )


def normalize_house(vendor: str) -> str:
    v = strip_accents(vendor).strip()
    return BRAND_ALIASES.get(v.lower(), v or "Fragrance House")


def parse_single_size_ml(text: str) -> int:
    """Extracts an explicit ml or fl oz volume from a single string; returns -1 if none found."""
    t = text.lower()
    ml_matches = re.findall(r"(\d+(?:\.\d+)?)\s*ml\b", t)
    if ml_matches:
        vals = [int(round(float(m))) for m in ml_matches if 1 <= float(m) <= 500]
        if vals:
            return min(vals)

    oz_matches = re.findall(r"(\d+(?:\.\d+)?)\s*(?:fl\.?\s*)?oz\b", t)
    if oz_matches:
        mapping = {
            0.03: 1, 0.05: 2, 0.07: 2, 0.10: 3, 0.17: 5, 0.27: 8,
            0.33: 10, 0.34: 10, 0.5: 15, 0.67: 20,
            1.0: 30, 1.7: 50, 2.0: 60, 2.5: 75, 3.0: 90,
            3.3: 100, 3.4: 100, 4.2: 125, 5.0: 150, 6.7: 200, 6.8: 200
        }
        parsed = []
        for raw_oz in oz_matches:
            oz = float(raw_oz)
            matched = None
            for k, v in mapping.items():
                if abs(oz - k) <= 0.06:
                    matched = v
                    break
            parsed.append(matched if matched is not None else int(round(oz * 29.57)))
        if parsed:
            return min(parsed)
    return -1


def resolve_variant_size_ml(title: str, var_title: str = "") -> int:
    if var_title and var_title.lower().strip() not in ("default title", "default"):
        v_ml = parse_single_size_ml(var_title)
        if v_ml > 0:
            return v_ml
    return parse_single_size_ml(title)


def is_valid_full_bottle(title: str, var_title: str, size_ml: int, price: float, tier: str) -> bool:
    combined = f"{title} {var_title}".lower()
    if any(bad in combined for bad in NON_FRAGRANCE_EXCLUDE_TERMS):
        return False
    if any(dk in combined for dk in DECANT_KEYWORDS):
        return False
    if size_ml < MIN_BOTTLE_ML:
        return False
    if price < 28 or price > 1500:
        return False
    ppml = price / float(size_ml)
    if tier in ("Niche", "High-End Designer") and ppml < 0.45:
        return False
    if ppml < 0.25:
        return False
    return True


def is_strict_fragrance(title: str, category: str = "", adv_category: str = "") -> bool:
    t_low = title.lower()
    cat_low = f"{category} {adv_category}".lower()

    if any(bad in t_low for bad in NON_FRAGRANCE_EXCLUDE_TERMS):
        return False
    if any(bad in cat_low for bad in ("watch", "eyewear", "sunglasses", "jewelry", "handbag", "apparel", "clothing", "shoe", "skin care", "hair care", "makeup", "cosmetics")):
        return False
    if cat_low.strip() and not any(w in cat_low for w in ("fragrance", "perfume", "cologne")):
        return False
    if not STRICT_CONCENTRATION_RE.search(title):
        return False
    return parse_single_size_ml(title) > 0


def normalize_title(raw_title: str, vendor: str = ""):
    house = normalize_house(vendor)
    clean = strip_accents(raw_title)
    clean = re.sub(r"\(.*?\)|\[.*?\]", " ", clean)

    clean = re.sub(rf"\b{re.escape(house)}\b", " ", clean, flags=re.IGNORECASE)
    if vendor:
        clean = re.sub(rf"\b{re.escape(strip_accents(vendor))}\b", " ", clean, flags=re.IGNORECASE)

    conc_map = [
        (r"\beau\s+de\s+parfum\b", "EDP"),
        (r"\beau\s+de\s+toilette\b", "EDT"),
        (r"\beau\s+de\s+cologne\b", "EDC"),
        (r"\bextrait\s+de\s+parfum\b", "Extrait"),
        (r"\bparfum\s+extrait\b", "Extrait"),
    ]
    for pattern, repl in conc_map:
        clean = re.sub(pattern, repl, clean, flags=re.IGNORECASE)

    clean = re.sub(
        r"\b(\d+(?:\.\d+)?\s*(?:ml|fl\.?\s*oz|oz)|decant|sample|travel\s*spray|vial|tester|new in box|nib|sealed|in box|no box|spray|vaporisateur|natural|for men|for women|men's|women's|ladies|unisex|by)\b",
        " ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"['’`]", "", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" -–—|:,.")

    display_name = clean or raw_title
    slug_key = re.sub(r"[^a-z0-9]+", "-", f"{house.lower()}-{display_name.lower()}").strip("-")
    return display_name, slug_key


def classify_tier(house: str) -> str:
    h = house.lower().strip()
    if any(b in h for b in NICHE_BRANDS):
        return "Niche"
    if any(b in h for b in HIGH_END_BRANDS):
        return "High-End Designer"
    return "Designer"


def normalize_cj_store_name(adv_name: str, link: str, adv_id: str = "") -> str:
    text = f"{adv_name} {link}".lower()
    if "jomashop" in text or adv_id == "2746548":
        return "Jomashop"
    if "fragranceshop" in text or "fragrance shop" in text:
        return "FragranceShop"
    return adv_name.strip() or "CJ Partner"


def fetch_cj_products():
    """Fetches strictly verified fragrance bottles & samples from CJ GraphQL API."""
    token = os.environ.get("CJ_PERSONAL_TOKEN", "").strip()
    company_id = os.environ.get("CJ_COMPANY_ID", "").strip()
    website_id = os.environ.get("CJ_WEBSITE_ID", "").strip()
    advertiser_raw = os.environ.get("CJ_ADVERTISER_IDS", "").strip()

    if not token or not company_id or not website_id:
        print("[CJ API] Missing credentials; skipping CJ sync.")
        return [], []

    advertiser_ids = [a.strip() for a in advertiser_raw.split(",") if a.strip().isdigit()]
    targets = advertiser_ids if advertiser_ids else [""]

    bottles = []
    decants = []
    keywords_list = ["eau de parfum", "eau de toilette", "parfum", "cologne", "extrait"]

    for adv_id in targets:
        adv_bottles = 0
        adv_decants = 0
        partner_filter = f"partnerIds: [{adv_id}]," if adv_id else ""

        for kw in keywords_list:
            query = f"""
            {{
              products(
                companyId: "{company_id}",
                {partner_filter}
                keywords: "{kw}",
                limit: 1000
              ) {{
                resultList {{
                  title
                  brand
                  advertiserName
                  advertiserCategory
                  googleProductCategory {{ name }}
                  price {{ amount }}
                  salePrice {{ amount }}
                  linkCode(pid: "{website_id}") {{
                    clickUrl
                  }}
                }}
              }}
            }}
            """
            req = urllib.request.Request(
                "https://ads.api.cj.com/query",
                data=json.dumps({"query": query}).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as exc:
                print(f"[CJ API][{adv_id or 'ALL'}] Query '{kw}' failed: {exc}")
                continue

            if data.get("errors"):
                print(f"[CJ API][{adv_id or 'ALL'}] GraphQL error on '{kw}': {data['errors']}")
                continue

            products_node = (data.get("data") or {}).get("products") or {}
            results = products_node.get("resultList") or []

            for item in results:
                title = (item.get("title") or "").strip()
                raw_brand = (item.get("brand") or "Designer").strip()
                house = normalize_house(raw_brand)
                category = (((item.get("googleProductCategory") or {}).get("name")) or "").strip()
                adv_category = (item.get("advertiserCategory") or "").strip()
                link = (((item.get("linkCode") or {}).get("clickUrl")) or "").strip()
                adv_name = (item.get("advertiserName") or "").strip()
                if not title or not link:
                    continue

                if not is_strict_fragrance(title, category, adv_category):
                    continue

                try:
                    reg_price = float(((item.get("price") or {}).get("amount")) or 0)
                    sale_price = float(((item.get("salePrice") or {}).get("amount")) or 0)
                except ValueError:
                    continue

                price = sale_price if 0 < sale_price < reg_price else reg_price
                if price <= 0 or price > 1500:
                    continue

                store_name = normalize_cj_store_name(adv_name, link, adv_id)
                size_ml = parse_single_size_ml(title)
                if size_ml <= 0:
                    continue

                tier = classify_tier(house)
                is_tester = "tester" in title.lower()
                clean_name, slug = normalize_title(title, house)

                if 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
                    decants.append({
                        "slug": f"decant-{slug}",
                        "house": house,
                        "name": clean_name,
                        "notes": ["CJ Verified"],
                        "option": {
                            "ml": size_ml,
                            "label": f"{size_ml}ml Sample",
                            "price": round(price, 2),
                            "store": store_name,
                            "isAffiliate": True,
                            "url": link,
                        }
                    })
                    adv_decants += 1
                elif is_valid_full_bottle(title, "", size_ml, price, tier):
                    retail = round(reg_price) if reg_price > price else round(price * 1.35)
                    bottles.append({
                        "slug": slug,
                        "name": clean_name,
                        "house": house,
                        "tier": tier,
                        "notes": ["CJ Partner Feed"],
                        "size_ml": size_ml,
                        "is_tester": is_tester,
                        "retail": retail,
                        "offer": {
                            "store": store_name,
                            "price": round(price, 2),
                            "isAffiliate": True,
                            "badge": "CJ Affiliate Deal",
                            "url": link,
                        }
                    })
                    adv_bottles += 1
            time.sleep(0.4)

        print(f"[CJ API][Advertiser {adv_id or 'ALL'}] Collected {adv_bottles} fragrances & {adv_decants} samples")

    print(f"[CJ API Total] Collected {len(bottles)} full bottles and {len(decants)} samples")
    return bottles, decants


def fetch_shopify_store(store_key: str, cfg: dict, cad_to_usd: float = 0.701):
    bottles = []
    decants = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; InTheNoseCatalogSync/1.0)"}
    fx_multiplier = cad_to_usd if cfg.get("currency") == "CAD" else 1.0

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
            raw_vendor = prod.get("vendor", "").strip() or "Fragrance House"
            house = normalize_house(raw_vendor)
            handle = prod.get("handle", "")
            tags = [t.strip() for t in prod.get("tags", []) if isinstance(t, str)]

            if any(bad in title.lower() for bad in NON_FRAGRANCE_EXCLUDE_TERMS):
                continue

            tier = classify_tier(house)

            for var in prod.get("variants", []):
                if not var.get("available", False):
                    continue
                try:
                    raw_price = float(var.get("price", 0))
                    raw_compare_at = float(var.get("compare_at_price") or 0)
                except ValueError:
                    continue

                price = round(raw_price * fx_multiplier, 2)
                compare_at = round(raw_compare_at * fx_multiplier, 2)

                var_title = var.get("title", "").strip()
                combined_text = f"{title} {var_title}".lower()
                size_ml = resolve_variant_size_ml(title, var_title)
                if size_ml <= 0:
                    continue

                is_tester = "tester" in combined_text
                clean_name, slug = normalize_title(title, house)

                product_url = f"https://{cfg['domain']}/products/{handle}"
                if cfg["is_affiliate"]:
                    base = cfg["url_template"]
                    if "?" in base and ("sca_ref=" in base or "ref=" in base):
                        ref_query = base.split("?", 1)[1]
                        product_url = f"https://{cfg['domain']}/products/{handle}?{ref_query}"
                    else:
                        product_url = base

                if (1 <= size_ml <= MAX_DECANT_ML or any(dk in combined_text for dk in DECANT_KEYWORDS)) and 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
                    decants.append({
                        "slug": f"decant-{slug}",
                        "house": house,
                        "name": clean_name,
                        "notes": tags[:3] if tags else ["Vetted Sample"],
                        "option": {
                            "ml": size_ml,
                            "label": f"{size_ml}ml Decant",
                            "price": price,
                            "store": cfg["name"],
                            "isAffiliate": cfg["is_affiliate"],
                            "url": product_url,
                        }
                    })
                elif is_valid_full_bottle(title, var_title, size_ml, price, tier):
                    bottles.append({
                        "slug": slug,
                        "name": clean_name,
                        "house": house,
                        "tier": tier,
                        "notes": tags[:4] if tags else ["Verified Stock"],
                        "size_ml": size_ml,
                        "is_tester": is_tester,
                        "retail": round(compare_at) if compare_at > price else round(price * 1.32),
                        "offer": {
                            "store": cfg["name"],
                            "price": price,
                            "isAffiliate": cfg["is_affiliate"],
                            "badge": cfg["badge"],
                            "url": product_url,
                        }
                    })
        time.sleep(0.5)

    print(f"[{cfg['name']}] Collected {len(bottles)} full bottles & {len(decants)} samples")
    return bottles, decants


def build_catalog():
    history = {}
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            history = json.load(f)

    cad_to_usd = get_cad_to_usd_rate()
    all_bottles = []
    all_decants = []

    for key, cfg in AFFILIATE_CONFIG.items():
        if cfg.get("shopify"):
            b, d = fetch_shopify_store(key, cfg, cad_to_usd=cad_to_usd)
            all_bottles.extend(b)
            all_decants.extend(d)

    cj_b, cj_d = fetch_cj_products()
    all_bottles.extend(cj_b)
    all_decants.extend(cj_d)

    grouped_bottles = {}
    for entry in all_bottles:
        slug = entry["slug"]
        if slug not in grouped_bottles:
            grouped_bottles[slug] = {
                "id": slug,
                "name": entry["name"],
                "house": entry["house"],
                "tier": entry["tier"],
                "notes": entry["notes"],
                "sizes_map": {},
            }

        size_key = f"{entry['size_ml']}_{'tester' if entry['is_tester'] else 'retail'}"
        size_label = f"{entry['size_ml']}ml Tester" if entry["is_tester"] else f"{entry['size_ml']}ml"

        if size_key not in grouped_bottles[slug]["sizes_map"]:
            grouped_bottles[slug]["sizes_map"][size_key] = {
                "ml": entry["size_ml"],
                "label": size_label,
                "isTester": entry["is_tester"],
                "retail": entry["retail"],
                "offers_by_store": {},
            }

        s_bucket = grouped_bottles[slug]["sizes_map"][size_key]
        s_bucket["retail"] = max(s_bucket["retail"], entry["retail"])
        store = entry["offer"]["store"]
        if store not in s_bucket["offers_by_store"] or entry["offer"]["price"] < s_bucket["offers_by_store"][store]["price"]:
            s_bucket["offers_by_store"][store] = entry["offer"]

    final_fragrances = []
    for slug, frag in grouped_bottles.items():
        sizes_list = []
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
                "notes": frag["notes"],
                "sizes": sizes_list,
            })

    final_fragrances.sort(key=lambda f: (-max(len(s["offers"]) for s in f["sizes"]), f["house"], f["name"]))

    grouped_decants = {}
    for d in all_decants:
        slug = d["slug"]
        if slug not in grouped_decants:
            grouped_decants[slug] = {
                "id": slug,
                "house": d["house"],
                "name": d["name"],
                "notes": d["notes"],
                "options_map": {},
            }
        opt = d["option"]
        key = f"{opt['ml']}_{opt['store']}"
        if key not in grouped_decants[slug]["options_map"] or opt["price"] < grouped_decants[slug]["options_map"][key]["price"]:
            grouped_decants[slug]["options_map"][key] = opt

    final_decants = []
    for slug, dec in grouped_decants.items():
        opts = sorted(dec["options_map"].values(), key=lambda x: (x["ml"], x["price"]))
        if opts:
            final_decants.append({
                "id": dec["id"],
                "house": dec["house"],
                "name": dec["name"],
                "notes": dec["notes"],
                "options": opts,
            })

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "totalFragrances": len(final_fragrances),
        "totalDecants": len(final_decants),
        "fragrances": final_fragrances,
        "decants": final_decants,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))

    print(f"Saved {len(final_fragrances)} full bottles and {len(final_decants)} decants to {OUTPUT_FILE}")


if __name__ == "__main__":
    build_catalog()import json
import os
import re
import time
import unicodedata
import urllib.request
from datetime import datetime, timezone

OUTPUT_FILE = "catalog.json"
HISTORY_FILE = "price_history.json"
MIN_BOTTLE_ML = 30
MAX_DECANT_ML = 15

AFFILIATE_CONFIG = {
    "aromatrail": {
        "name": "Aromatrail",
        "domain": "aromatrail.com",
        "is_affiliate": True,
        "badge": "Fastest Shipping • Partner",
        "url_template": "https://www.aromatrail.com?sca_ref=9827951.AhP9px18gIFX",
        "shopify": True,
        "currency": "USD",
    },
    "olfactoryfactory": {
        "name": "Olfactory Factory LLC",
        "domain": "olfactoryfactoryllc.com",
        "is_affiliate": True,
        "badge": "Partner Link",
        "url_template": "https://www.olfactoryfactoryllc.com/kelwinrios",
        "shopify": True,
        "currency": "USD",
    },
    "hdys": {
        "name": "HDYS Parfums",
        "domain": "parfums-hdys.myshopify.com",
        "is_affiliate": True,
        "badge": "Partner Discount",
        "url_template": "https://parfums-hdys.myshopify.com?ref=kelwin_rios",
        "shopify": True,
        "currency": "USD",
    },
    "fragflex": {
        "name": "FragFlex",
        "domain": "fragflex.com",
        "is_affiliate": True,
        "badge": "Partner Link",
        "url_template": "https://i.refs.cc/oexkeSxR",
        "shopify": True,
        "currency": "USD",
    },
    "argos": {
        "name": "Argos Fragrances",
        "domain": "buyargos.com",
        "is_affiliate": True,
        "badge": "10% Off Link",
        "url_template": "https://refrr.app/Vkp3BS0dTM/92064",
        "shopify": True,
        "currency": "USD",
    },
    "perfumeonline": {
        "name": "PerfumeOnline",
        "domain": "perfumeonline.ca",
        "is_affiliate": True,
        "badge": "$5 Off First Order (USD Conv.)",
        "url_template": "https://i.refs.cc/t2UzW4DC?smile_ref=eyJzbWlsZV9zb3VyY2UiOiJzbWlsZV91aSIsInNtaWxlX21lZGl1bSI6IiIsInNtaWxlX2NhbXBhaWduIjoicmVmZXJyYWxfcHJvZ3JhbSIsInNtaWxlX2N1c3RvbWVyX2lkIjoxODc5NzQ2MDYzfQ%3D%3D",
        "shopify": True,
        "currency": "CAD",
    },
    "aura": {
        "name": "Aura Fragrance",
        "domain": "aurafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted Grey-Market",
        "url_template": "https://www.aurafragrance.com",
        "shopify": True,
        "currency": "USD",
    },
    "venba": {
        "name": "Venba Fragrance",
        "domain": "venbafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted Niche Discounter",
        "url_template": "https://www.venbafragrance.com",
        "shopify": True,
        "currency": "USD",
    },
    "nevaeh": {
        "name": "Fragrance Nevaeh",
        "domain": "fragrance-nevaeh.com",
        "is_affiliate": False,
        "badge": "Vetted Boutique",
        "url_template": "https://fragrance-nevaeh.com",
        "shopify": True,
        "currency": "USD",
    },
    "fragrancelord": {
        "name": "FragranceLord",
        "domain": "fragrancelord.com",
        "is_affiliate": False,
        "badge": "Vetted Discounter",
        "url_template": "https://fragrancelord.com",
        "shopify": True,
        "currency": "USD",
    },
    "scentsangel": {
        "name": "ScentsAngel",
        "domain": "scentsangel.com",
        "is_affiliate": False,
        "badge": "Vetted Niche Store",
        "url_template": "https://www.scentsangel.com",
        "shopify": True,
        "currency": "USD",
    },
}

BRAND_ALIASES = {
    "pdm": "Parfums de Marly",
    "parfums de marly": "Parfums de Marly",
    "mfk": "Maison Francis Kurkdjian",
    "maison francis kurkdjian": "Maison Francis Kurkdjian",
    "ysl": "Yves Saint Laurent",
    "yves saint laurent": "Yves Saint Laurent",
    "christian dior": "Dior",
    "dior": "Dior",
    "kilian paris": "Kilian",
    "by kilian": "Kilian",
    "kilian": "Kilian",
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

STRICT_CONCENTRATION_RE = re.compile(
    r"\b(eau de parfum|edp|eau de toilette|edt|eau de cologne|edc|parfum|extrait|cologne|eau fraiche)\b",
    re.IGNORECASE,
)

DECANT_KEYWORDS = (
    "decant", "sample", "vial", "mini", "miniature", "splash", "dabber",
    "rollerball", "roll-on", "travel spray", "travel size", "atomizer"
)

NON_FRAGRANCE_EXCLUDE_TERMS = (
    # Apparel / clothing / textiles
    "cape", "tuxedo", "blazer", "jacket", "coat", "parka", "trench", "gown",
    "dress", "skirt", "trousers", "pants", "jeans", "shorts", "jumpsuit",
    "suit", "shirt", "blouse", "sweater", "cardigan", "hoodie", "pullover",
    "silk", "wool", "cashmere", "satin", "crepe", "denim", "linen", "velvet",
    "fleece", "nylon", "polyester", "cotton", "ladies", "womens", "women's",
    # Watches / eyewear / jewelry / accessories
    "watch", "watches", "automatic", "quartz", "chronograph", "dial", "strap",
    "bracelet", "sunglasses", "eyeglasses", "eyewear", "frame", "polarized",
    "handbag", "wallet", "tote", "crossbody", "backpack", "pouch", "clutch",
    "belt", "pen", "rollerball", "ballpoint", "fountain", "ring", "necklace",
    "earrings", "pendant", "cufflinks", "bangle", "shoe", "sneaker", "boot",
    "loafer", "sandal", "scarf", "tie", "hat", "cap",
    # Sets / skincare / haircare / bath / home
    "gift set", "set ", "lotion", "cream", "serum", "cleanser", "moisturizer",
    "sunscreen", "spf", "shampoo", "conditioner", "mask", "mascara",
    "lipstick", "lip gloss", "foundation", "concealer", "blush", "eyeshadow",
    "eyeliner", "nail", "deodorant", "aftershave", "after shave", "shower gel",
    "body wash", "body spray", "body mist", "hair mist", "candle", "diffuser",
    "soap", "powder", "balm", "oil", "empty", "case", "refill"
)


def get_cad_to_usd_rate() -> float:
    """Fetches live CAD -> USD exchange rate with a safe fallback."""
    fallback = 0.701
    try:
        req = urllib.request.Request(
            "https://open.er-api.com/v6/latest/CAD",
            headers={"User-Agent": "Mozilla/5.0 (compatible; InTheNoseCatalogSync/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        rate = float(((data.get("rates") or {}).get("USD")) or 0)
        if 0.55 <= rate <= 0.95:
            print(f"[FX] Live CAD -> USD rate: {rate:.4f}")
            return rate
    except Exception as exc:
        print(f"[FX] Live rate lookup failed ({exc}); using fallback {fallback}")
    return fallback


def strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(ch)
    )


def normalize_house(vendor: str) -> str:
    v = strip_accents(vendor).strip()
    return BRAND_ALIASES.get(v.lower(), v or "Fragrance House")


def parse_single_size_ml(text: str) -> int:
    """Extracts an explicit ml or fl oz volume from a single string; returns -1 if none found."""
    t = text.lower()
    ml_matches = re.findall(r"(\d+(?:\.\d+)?)\s*ml\b", t)
    if ml_matches:
        vals = [int(round(float(m))) for m in ml_matches if 1 <= float(m) <= 500]
        if vals:
            return min(vals)

    oz_matches = re.findall(r"(\d+(?:\.\d+)?)\s*(?:fl\.?\s*)?oz\b", t)
    if oz_matches:
        mapping = {
            0.03: 1, 0.05: 2, 0.07: 2, 0.10: 3, 0.17: 5, 0.27: 8,
            0.33: 10, 0.34: 10, 0.5: 15, 0.67: 20,
            1.0: 30, 1.7: 50, 2.0: 60, 2.5: 75, 3.0: 90,
            3.3: 100, 3.4: 100, 4.2: 125, 5.0: 150, 6.7: 200, 6.8: 200
        }
        parsed = []
        for raw_oz in oz_matches:
            oz = float(raw_oz)
            matched = None
            for k, v in mapping.items():
                if abs(oz - k) <= 0.06:
                    matched = v
                    break
            parsed.append(matched if matched is not None else int(round(oz * 29.57)))
        if parsed:
            return min(parsed)
    return -1


def resolve_variant_size_ml(title: str, var_title: str = "") -> int:
    if var_title and var_title.lower().strip() not in ("default title", "default"):
        v_ml = parse_single_size_ml(var_title)
        if v_ml > 0:
            return v_ml
    return parse_single_size_ml(title)


def is_valid_full_bottle(title: str, var_title: str, size_ml: int, price: float, tier: str) -> bool:
    combined = f"{title} {var_title}".lower()
    if any(bad in combined for bad in NON_FRAGRANCE_EXCLUDE_TERMS):
        return False
    if any(dk in combined for dk in DECANT_KEYWORDS):
        return False
    if size_ml < MIN_BOTTLE_ML:
        return False
    if price < 28 or price > 1500:
        return False
    ppml = price / float(size_ml)
    if tier in ("Niche", "High-End Designer") and ppml < 0.45:
        return False
    if ppml < 0.25:
        return False
    return True


def is_strict_fragrance(title: str, category: str = "", adv_category: str = "") -> bool:
    t_low = title.lower()
    cat_low = f"{category} {adv_category}".lower()

    if any(bad in t_low for bad in NON_FRAGRANCE_EXCLUDE_TERMS):
        return False
    if any(bad in cat_low for bad in ("watch", "eyewear", "sunglasses", "jewelry", "handbag", "apparel", "clothing", "shoe", "skin care", "hair care", "makeup", "cosmetics")):
        return False
    if cat_low.strip() and not any(w in cat_low for w in ("fragrance", "perfume", "cologne")):
        return False
    if not STRICT_CONCENTRATION_RE.search(title):
        return False
    return parse_single_size_ml(title) > 0


def normalize_title(raw_title: str, vendor: str = ""):
    house = normalize_house(vendor)
    clean = strip_accents(raw_title)
    clean = re.sub(r"\(.*?\)|\[.*?\]", " ", clean)

    clean = re.sub(rf"\b{re.escape(house)}\b", " ", clean, flags=re.IGNORECASE)
    if vendor:
        clean = re.sub(rf"\b{re.escape(strip_accents(vendor))}\b", " ", clean, flags=re.IGNORECASE)

    conc_map = [
        (r"\beau\s+de\s+parfum\b", "EDP"),
        (r"\beau\s+de\s+toilette\b", "EDT"),
        (r"\beau\s+de\s+cologne\b", "EDC"),
        (r"\bextrait\s+de\s+parfum\b", "Extrait"),
        (r"\bparfum\s+extrait\b", "Extrait"),
    ]
    for pattern, repl in conc_map:
        clean = re.sub(pattern, repl, clean, flags=re.IGNORECASE)

    clean = re.sub(
        r"\b(\d+(?:\.\d+)?\s*(?:ml|fl\.?\s*oz|oz)|decant|sample|travel\s*spray|vial|tester|new in box|nib|sealed|in box|no box|spray|vaporisateur|natural|for men|for women|men's|women's|ladies|unisex|by)\b",
        " ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"['’`]", "", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" -–—|:,.")

    display_name = clean or raw_title
    slug_key = re.sub(r"[^a-z0-9]+", "-", f"{house.lower()}-{display_name.lower()}").strip("-")
    return display_name, slug_key


def classify_tier(house: str) -> str:
    h = house.lower().strip()
    if any(b in h for b in NICHE_BRANDS):
        return "Niche"
    if any(b in h for b in HIGH_END_BRANDS):
        return "High-End Designer"
    return "Designer"


def normalize_cj_store_name(adv_name: str, link: str, adv_id: str = "") -> str:
    text = f"{adv_name} {link}".lower()
    if "jomashop" in text or adv_id == "2746548":
        return "Jomashop"
    if "fragranceshop" in text or "fragrance shop" in text:
        return "FragranceShop"
    return adv_name.strip() or "CJ Partner"


def fetch_cj_products():
    """Fetches strictly verified fragrance bottles & samples from CJ GraphQL API."""
    token = os.environ.get("CJ_PERSONAL_TOKEN", "").strip()
    company_id = os.environ.get("CJ_COMPANY_ID", "").strip()
    website_id = os.environ.get("CJ_WEBSITE_ID", "").strip()
    advertiser_raw = os.environ.get("CJ_ADVERTISER_IDS", "").strip()

    if not token or not company_id or not website_id:
        print("[CJ API] Missing credentials; skipping CJ sync.")
        return [], []

    advertiser_ids = [a.strip() for a in advertiser_raw.split(",") if a.strip().isdigit()]
    targets = advertiser_ids if advertiser_ids else [""]

    bottles = []
    decants = []
    keywords_list = ["eau de parfum", "eau de toilette", "parfum", "cologne", "extrait"]

    for adv_id in targets:
        adv_bottles = 0
        adv_decants = 0
        partner_filter = f"partnerIds: [{adv_id}]," if adv_id else ""

        for kw in keywords_list:
            query = f"""
            {{
              products(
                companyId: "{company_id}",
                {partner_filter}
                keywords: "{kw}",
                limit: 1000
              ) {{
                resultList {{
                  title
                  brand
                  advertiserName
                  advertiserCategory
                  googleProductCategory {{ name }}
                  price {{ amount }}
                  salePrice {{ amount }}
                  linkCode(pid: "{website_id}") {{
                    clickUrl
                  }}
                }}
              }}
            }}
            """
            req = urllib.request.Request(
                "https://ads.api.cj.com/query",
                data=json.dumps({"query": query}).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except Exception as exc:
                print(f"[CJ API][{adv_id or 'ALL'}] Query '{kw}' failed: {exc}")
                continue

            if data.get("errors"):
                print(f"[CJ API][{adv_id or 'ALL'}] GraphQL error on '{kw}': {data['errors']}")
                continue

            products_node = (data.get("data") or {}).get("products") or {}
            results = products_node.get("resultList") or []

            for item in results:
                title = (item.get("title") or "").strip()
                raw_brand = (item.get("brand") or "Designer").strip()
                house = normalize_house(raw_brand)
                category = (((item.get("googleProductCategory") or {}).get("name")) or "").strip()
                adv_category = (item.get("advertiserCategory") or "").strip()
                link = (((item.get("linkCode") or {}).get("clickUrl")) or "").strip()
                adv_name = (item.get("advertiserName") or "").strip()
                if not title or not link:
                    continue

                if not is_strict_fragrance(title, category, adv_category):
                    continue

                try:
                    reg_price = float(((item.get("price") or {}).get("amount")) or 0)
                    sale_price = float(((item.get("salePrice") or {}).get("amount")) or 0)
                except ValueError:
                    continue

                price = sale_price if 0 < sale_price < reg_price else reg_price
                if price <= 0 or price > 1500:
                    continue

                store_name = normalize_cj_store_name(adv_name, link, adv_id)
                size_ml = parse_single_size_ml(title)
                if size_ml <= 0:
                    continue

                tier = classify_tier(house)
                is_tester = "tester" in title.lower()
                clean_name, slug = normalize_title(title, house)

                if 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
                    decants.append({
                        "slug": f"decant-{slug}",
                        "house": house,
                        "name": clean_name,
                        "notes": ["CJ Verified"],
                        "option": {
                            "ml": size_ml,
                            "label": f"{size_ml}ml Sample",
                            "price": round(price, 2),
                            "store": store_name,
                            "isAffiliate": True,
                            "url": link,
                        }
                    })
                    adv_decants += 1
                elif is_valid_full_bottle(title, "", size_ml, price, tier):
                    retail = round(reg_price) if reg_price > price else round(price * 1.35)
                    bottles.append({
                        "slug": slug,
                        "name": clean_name,
                        "house": house,
                        "tier": tier,
                        "notes": ["CJ Partner Feed"],
                        "size_ml": size_ml,
                        "is_tester": is_tester,
                        "retail": retail,
                        "offer": {
                            "store": store_name,
                            "price": round(price, 2),
                            "isAffiliate": True,
                            "badge": "CJ Affiliate Deal",
                            "url": link,
                        }
                    })
                    adv_bottles += 1
            time.sleep(0.4)

        print(f"[CJ API][Advertiser {adv_id or 'ALL'}] Collected {adv_bottles} fragrances & {adv_decants} samples")

    print(f"[CJ API Total] Collected {len(bottles)} full bottles and {len(decants)} samples")
    return bottles, decants


def fetch_shopify_store(store_key: str, cfg: dict, cad_to_usd: float = 0.701):
    bottles = []
    decants = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; InTheNoseCatalogSync/1.0)"}
    fx_multiplier = cad_to_usd if cfg.get("currency") == "CAD" else 1.0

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
            raw_vendor = prod.get("vendor", "").strip() or "Fragrance House"
            house = normalize_house(raw_vendor)
            handle = prod.get("handle", "")
            tags = [t.strip() for t in prod.get("tags", []) if isinstance(t, str)]

            if any(bad in title.lower() for bad in NON_FRAGRANCE_EXCLUDE_TERMS):
                continue

            tier = classify_tier(house)

            for var in prod.get("variants", []):
                if not var.get("available", False):
                    continue
                try:
                    raw_price = float(var.get("price", 0))
                    raw_compare_at = float(var.get("compare_at_price") or 0)
                except ValueError:
                    continue

                price = round(raw_price * fx_multiplier, 2)
                compare_at = round(raw_compare_at * fx_multiplier, 2)

                var_title = var.get("title", "").strip()
                combined_text = f"{title} {var_title}".lower()
                size_ml = resolve_variant_size_ml(title, var_title)
                if size_ml <= 0:
                    continue

                is_tester = "tester" in combined_text
                clean_name, slug = normalize_title(title, house)

                product_url = f"https://{cfg['domain']}/products/{handle}"
                if cfg["is_affiliate"]:
                    base = cfg["url_template"]
                    if "?" in base and ("sca_ref=" in base or "ref=" in base):
                        ref_query = base.split("?", 1)[1]
                        product_url = f"https://{cfg['domain']}/products/{handle}?{ref_query}"
                    else:
                        product_url = base

                if (1 <= size_ml <= MAX_DECANT_ML or any(dk in combined_text for dk in DECANT_KEYWORDS)) and 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
                    decants.append({
                        "slug": f"decant-{slug}",
                        "house": house,
                        "name": clean_name,
                        "notes": tags[:3] if tags else ["Vetted Sample"],
                        "option": {
                            "ml": size_ml,
                            "label": f"{size_ml}ml Decant",
                            "price": price,
                            "store": cfg["name"],
                            "isAffiliate": cfg["is_affiliate"],
                            "url": product_url,
                        }
                    })
                elif is_valid_full_bottle(title, var_title, size_ml, price, tier):
                    bottles.append({
                        "slug": slug,
                        "name": clean_name,
                        "house": house,
                        "tier": tier,
                        "notes": tags[:4] if tags else ["Verified Stock"],
                        "size_ml": size_ml,
                        "is_tester": is_tester,
                        "retail": round(compare_at) if compare_at > price else round(price * 1.32),
                        "offer": {
                            "store": cfg["name"],
                            "price": price,
                            "isAffiliate": cfg["is_affiliate"],
                            "badge": cfg["badge"],
                            "url": product_url,
                        }
                    })
        time.sleep(0.5)

    print(f"[{cfg['name']}] Collected {len(bottles)} full bottles & {len(decants)} samples")
    return bottles, decants


def build_catalog():
    history = {}
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            history = json.load(f)

    cad_to_usd = get_cad_to_usd_rate()
    all_bottles = []
    all_decants = []

    for key, cfg in AFFILIATE_CONFIG.items():
        if cfg.get("shopify"):
            b, d = fetch_shopify_store(key, cfg, cad_to_usd=cad_to_usd)
            all_bottles.extend(b)
            all_decants.extend(d)

    cj_b, cj_d = fetch_cj_products()
    all_bottles.extend(cj_b)
    all_decants.extend(cj_d)

    grouped_bottles = {}
    for entry in all_bottles:
        slug = entry["slug"]
        if slug not in grouped_bottles:
            grouped_bottles[slug] = {
                "id": slug,
                "name": entry["name"],
                "house": entry["house"],
                "tier": entry["tier"],
                "notes": entry["notes"],
                "sizes_map": {},
            }

        size_key = f"{entry['size_ml']}_{'tester' if entry['is_tester'] else 'retail'}"
        size_label = f"{entry['size_ml']}ml Tester" if entry["is_tester"] else f"{entry['size_ml']}ml"

        if size_key not in grouped_bottles[slug]["sizes_map"]:
            grouped_bottles[slug]["sizes_map"][size_key] = {
                "ml": entry["size_ml"],
                "label": size_label,
                "isTester": entry["is_tester"],
                "retail": entry["retail"],
                "offers_by_store": {},
            }

        s_bucket = grouped_bottles[slug]["sizes_map"][size_key]
        s_bucket["retail"] = max(s_bucket["retail"], entry["retail"])
        store = entry["offer"]["store"]
        if store not in s_bucket["offers_by_store"] or entry["offer"]["price"] < s_bucket["offers_by_store"][store]["price"]:
            s_bucket["offers_by_store"][store] = entry["offer"]

    final_fragrances = []
    for slug, frag in grouped_bottles.items():
        sizes_list = []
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
                "notes": frag["notes"],
                "sizes": sizes_list,
            })

    final_fragrances.sort(key=lambda f: (-max(len(s["offers"]) for s in f["sizes"]), f["house"], f["name"]))

    grouped_decants = {}
    for d in all_decants:
        slug = d["slug"]
        if slug not in grouped_decants:
            grouped_decants[slug] = {
                "id": slug,
                "house": d["house"],
                "name": d["name"],
                "notes": d["notes"],
                "options_map": {},
            }
        opt = d["option"]
        key = f"{opt['ml']}_{opt['store']}"
        if key not in grouped_decants[slug]["options_map"] or opt["price"] < grouped_decants[slug]["options_map"][key]["price"]:
            grouped_decants[slug]["options_map"][key] = opt

    final_decants = []
    for slug, dec in grouped_decants.items():
        opts = sorted(dec["options_map"].values(), key=lambda x: (x["ml"], x["price"]))
        if opts:
            final_decants.append({
                "id": dec["id"],
                "house": dec["house"],
                "name": dec["name"],
                "notes": dec["notes"],
                "options": opts,
            })

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "totalFragrances": len(final_fragrances),
        "totalDecants": len(final_decants),
        "fragrances": final_fragrances,
        "decants": final_decants,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))

    print(f"Saved {len(final_fragrances)} full bottles and {len(final_decants)} decants to {OUTPUT_FILE}")


if __name__ == "__main__":
    build_catalog()
