import csv
import gzip
import html
import io
import json
import os
import re
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

OUTPUT_FILE = "catalog.json"
HISTORY_FILE = "price_history.json"
MIN_BOTTLE_ML = 30
MAX_DECANT_ML = 15

ALL_17_STORES = [
    "Aromatrail",
    "Olfactory Factory LLC",
    "HDYS Parfums",
    "FragFlex",
    "Jomashop",
    "FragranceShop",
    "Argos Fragrances",
    "PerfumeOnline",
    "The Perfume Spot",
    "Aura Fragrance",
    "Venba Fragrance",
    "Fragrance Nevaeh",
    "FragranceLord",
    "EdiscountPerfumes",
    "ScentsAngel",
    "MaxAroma",
    "Fragrance.com",
]

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
}

AFFILIATE_CONFIG = {
    "aromatrail": {
        "name": "Aromatrail",
        "domain": "aromatrail.com",
        "is_affiliate": True,
        "badge": "Partner",
        "url_template": "https://www.aromatrail.com?sca_ref=9827951.AhP9px18gIFX",
        "append_to_product": True,
        "shopify": True,
        "currency": "USD",
    },
    "olfactoryfactory": {
        "name": "Olfactory Factory LLC",
        "domain": "olfactoryfactoryllc.com",
        "is_affiliate": True,
        "badge": "Partner",
        "url_template": "https://www.olfactoryfactoryllc.com/kelwinrios",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "hdys": {
        "name": "HDYS Parfums",
        "domain": "parfums-hdys.myshopify.com",
        "is_affiliate": True,
        "badge": "Partner",
        "url_template": "https://parfums-hdys.myshopify.com?ref=kelwin_rios",
        "append_to_product": True,
        "shopify": True,
        "currency": "USD",
    },
    "fragflex": {
        "name": "FragFlex",
        "domain": "fragflex.com",
        "is_affiliate": True,
        "badge": "Partner",
        "url_template": "https://i.refs.cc/oexkeSxR",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "argos": {
        "name": "Argos Fragrances",
        "domain": "buyargos.com",
        "is_affiliate": True,
        "badge": "10% Off Link",
        "url_template": "https://refrr.app/Vkp3BS0dTM/92064",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "perfumeonline": {
        "name": "PerfumeOnline",
        "domain": "perfumeonline.com",
        "is_affiliate": True,
        "badge": "$5 Off Link",
        "url_template": "https://i.refs.cc/nc1G0t2Q",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "aura": {
        "name": "Aura Fragrance",
        "domain": "aurafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted",
        "url_template": "https://www.aurafragrance.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "venba": {
        "name": "Venba Fragrance",
        "domain": "venbafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted",
        "url_template": "https://www.venbafragrance.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "nevaeh": {
        "name": "Fragrance Nevaeh",
        "domain": "fragrance-nevaeh.com",
        "is_affiliate": False,
        "badge": "Vetted",
        "url_template": "https://fragrance-nevaeh.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "fragrancelord": {
        "name": "FragranceLord",
        "domain": "fragrancelord.com",
        "is_affiliate": False,
        "badge": "Vetted",
        "url_template": "https://fragrancelord.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "scentsangel": {
        "name": "ScentsAngel",
        "domain": "scentsangel.com",
        "is_affiliate": False,
        "badge": "Vetted",
        "url_template": "https://www.scentsangel.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
}

NON_SHOPIFY_STORES = [
    {
        "name": "MaxAroma",
        "domain": "www.maxaroma.com",
        "sitemaps": ["https://www.maxaroma.com/sitemap.xml", "https://www.maxaroma.com/sitemap_index.xml"],
        "feed_env": "MAXAROMA_FEED_URL",
        "url_include": ("/fragrance/", "/product/"),
        "is_affiliate": False,
        "badge": "Vetted",
        "default_url": "https://www.maxaroma.com",
    },
    {
        "name": "The Perfume Spot",
        "domain": "theperfumespot.com",
        "sitemaps": ["https://theperfumespot.com/sitemap.xml", "https://theperfumespot.com/xmlsitemap.php"],
        "feed_env": "PERFUMESPOT_FEED_URL",
        "url_include": (".html", "/product", "-by-"),
        "is_affiliate": False,
        "badge": "Vetted",
        "default_url": "https://theperfumespot.com",
    },
    {
        "name": "EdiscountPerfumes",
        "domain": "ediscountperfumes.com",
        "sitemaps": ["https://ediscountperfumes.com/sitemap.xml", "https://ediscountperfumes.com/xmlsitemap.php"],
        "feed_env": "EDISCOUNT_FEED_URL",
        "url_include": (".html", "/product", "-by-", "-oz-"),
        "is_affiliate": False,
        "badge": "Vetted",
        "default_url": "https://ediscountperfumes.com",
    },
    {
        "name": "Fragrance.com",
        "domain": "www.fragrance.com",
        "sitemaps": ["https://www.fragrance.com/sitemap.xml", "https://www.fragrance.com/sitemap_index.xml"],
        "feed_env": "FRAGRANCECOM_FEED_URL",
        "url_include": ("/product/", "/cologne/", "/perfume/"),
        "is_affiliate": False,
        "badge": "Vetted",
        "default_url": "https://www.fragrance.com",
    },
]

BRAND_ALIASES = {
    "pdm": "Parfums de Marly",
    "parfums de marly": "Parfums de Marly",
    "marly": "Parfums de Marly",
    "mfk": "Maison Francis Kurkdjian",
    "maison francis kurkdjian": "Maison Francis Kurkdjian",
    "ysl": "Yves Saint Laurent",
    "yves saint laurent": "Yves Saint Laurent",
    "christian dior": "Dior",
    "dior": "Dior",
    "kilian paris": "Kilian",
    "by kilian": "Kilian",
    "kilian": "Kilian",
    "giorgio armani": "Giorgio Armani",
    "armani": "Giorgio Armani",
    "dolce & gabbana": "Dolce & Gabbana",
    "dolce and gabbana": "Dolce & Gabbana",
    "dolce gabbana": "Dolce & Gabbana",
    "jean paul gaultier": "Jean Paul Gaultier",
    "jpg": "Jean Paul Gaultier",
    "paco rabanne": "Rabanne",
    "rabanne": "Rabanne",
    "viktor & rolf": "Viktor & Rolf",
    "viktor and rolf": "Viktor & Rolf",
    "frederic malle": "Frederic Malle",
    "roja parfums": "Roja",
    "roja dove": "Roja",
    "roja": "Roja",
    "maison margiela": "Maison Margiela",
    "replica": "Maison Margiela",
    "acqua di parma": "Acqua di Parma",
    "bond no 9": "Bond No. 9",
    "bond no. 9": "Bond No. 9",
    "penhaligons": "Penhaligon's",
    "penhaligon's": "Penhaligon's",
    "tiziana terenzi": "Tiziana Terenzi",
    "bdk": "BDK Parfums",
    "bdk parfums": "BDK Parfums",
}

NICHE_BRANDS = {
    "creed", "parfums de marly", "maison francis kurkdjian", "mfk", "initio",
    "nishane", "xerjoff", "amouage", "byredo", "le labo", "kilian", "argos",
    "roja", "clive christian", "memo paris", "pdm", "mancera", "montale",
    "bdk parfums", "ex nihilo", "frederic malle", "penhaligon's", "tiziana terenzi",
    "acqua di parma", "diptyque", "jo malone", "bond no. 9", "maison margiela",
    "ortoparisi", "orto parisi", "nasomatto", "sospiro", "casamorati",
    "electimuss", "stephane humbert lucas", "zoologist", "mind games", "ath",
    "aaron terence hughes", "vilhelm", "fragrance du bois", "thameen", "ormonde jayne"
}

HIGH_END_BRANDS = {
    "tom ford", "louis vuitton", "chanel", "guerlain", "celine", "ysl",
    "yves saint laurent", "dior", "christian dior", "hermes", "cartier", "loewe",
    "bvlgari", "bulgari", "givenchy", "valentino", "prada"
}

STORE_VENDOR_NAMES = {
    "aromatrail", "olfactory factory", "olfactory factory llc", "hdys parfums",
    "fragflex", "perfumeonline", "aura fragrance", "venba fragrance",
    "fragrance nevaeh", "fragrancelord", "scentsangel", "jomashop",
    "fragranceshop", "the perfume spot", "maxaroma", "fragrance.com",
    "ediscountperfumes", "fragrance house", "designer house", "default",
    "warehouse", "store", "perfume", "fragrance", "niche"
}

KNOWN_HOUSES = sorted(
    set(BRAND_ALIASES.values()) | NICHE_BRANDS | HIGH_END_BRANDS | {
        "versace", "giorgio armani", "armani", "jean paul gaultier", "jpg",
        "paco rabanne", "rabanne", "valentino", "prada", "gucci", "burberry",
        "dolce & gabbana", "dolce gabbana", "givenchy", "hermes", "guerlain",
        "azzaro", "viktor & rolf", "montblanc", "bvlgari", "acqua di parma",
        "diptyque", "jo malone", "bond no. 9", "maison margiela", "marly",
        "carolina herrera", "hugo boss", "boss", "calvin klein", "davidoff",
        "issey miyake", "kenzo", "lacoste", "lancome", "mugler", "thierry mugler",
        "narciso rodriguez", "ralph lauren", "coach", "jimmy choo", "mercedes-benz",
        "bentley", "ferrari", "dunhill", "john varvatos", "abercrombie & fitch",
        "hollister", "nautica", "salvatore ferragamo", "ferragamo", "moschino",
        "missoni", "rochas", "lalique", "boucheron", "van cleef & arpels"
    },
    key=len,
    reverse=True,
)

DECANT_RE = re.compile(
    r"\b(decant|sample|vial|mini|miniature|splash|dabber|rollerball|roll-on|travel\s*spray|travel\s*size|atomizer)\b",
    re.IGNORECASE,
)

NON_FRAGRANCE_RE = re.compile(
    r"\b("
    r"cape|tuxedo|blazer|jacket|coat|parka|trench|gown|dress|skirt|trousers|pants|jeans|shorts|jumpsuit|suit|shirt|blouse|sweater|cardigan|hoodie|pullover|"
    r"watch|watches|automatic|quartz|chronograph|dial|strap|bracelet|sunglasses|eyeglasses|eyewear|polarized|"
    r"handbag|wallet|tote|crossbody|backpack|pouch|clutch|belt|ballpoint|fountain|ring|necklace|earrings|pendant|cufflinks|bangle|"
    r"shoe|sneaker|boot|loafer|sandal|scarf|tie|hat|"
    r"gift\s*set|lotion|cream|serum|cleanser|moisturizer|sunscreen|spf|shampoo|conditioner|mascara|"
    r"lipstick|lip\s*gloss|foundation|concealer|blush|eyeshadow|eyeliner|deodorant|aftershave|after\s*shave|"
    r"shower\s*gel|body\s*wash|body\s*spray|body\s*mist|hair\s*mist|candle|diffuser|soap|powder|balm|empty\s*bottle|refill\s*cartridge"
    r")\b",
    re.IGNORECASE,
)

CONC_TOKENS = {"edp", "edt", "edc", "parfum", "extrait"}


def build_store_url(cfg: dict, handle: str = "") -> str:
    base = (cfg.get("url_template") or f"https://{cfg['domain']}").strip()
    if cfg.get("is_affiliate") and cfg.get("append_to_product") and handle and "?" in base:
        ref_query = base.split("?", 1)[1]
        sep = "&" if "?" in handle else "?"
        return f"https://{cfg['domain']}/products/{handle}{sep}{ref_query}"
    if cfg.get("is_affiliate"):
        return base
    return f"https://{cfg['domain']}/products/{handle}" if handle else base


def _read_url_bytes(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers=BROWSER_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if url.endswith(".gz") or raw[:2] == b"\x1f\x8b":
            return gzip.decompress(raw)
        return raw


def get_cad_to_usd_rate() -> float:
    fallback = 0.701
    try:
        data = json.loads(_read_url_bytes("https://open.er-api.com/v6/latest/CAD", timeout=10).decode("utf-8"))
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


def resolve_house(raw_vendor: str, raw_title: str = "") -> str:
    v_clean = strip_accents(raw_vendor).strip()
    v_low = v_clean.lower()
    if v_low in BRAND_ALIASES:
        return BRAND_ALIASES[v_low]
    for h in KNOWN_HOUSES:
        if v_low == h.lower():
            return BRAND_ALIASES.get(h.lower(), h.title() if h.islower() else h)

    t_clean = strip_accents(raw_title).lower()
    for h in KNOWN_HOUSES:
        if re.search(rf"\b{re.escape(h.lower())}\b", t_clean):
            return BRAND_ALIASES.get(h.lower(), h.title() if h.islower() else h)

    if v_clean and v_low not in STORE_VENDOR_NAMES:
        return v_clean
    return "Designer House"


def clean_shopify_tags(tags: list) -> list:
    cleaned = []
    for t in tags:
        s = str(t).strip()
        if not s or len(s) > 22:
            continue
        if "_" in s or any(ch.isdigit() for ch in s):
            continue
        if s.lower() in ("b2s", "men", "women", "unisex", "niche", "designer", "perfume", "cologne", "fragrance", "tester", "new"):
            continue
        cleaned.append(s)
    return cleaned[:3] if cleaned else ["Verified Stock"]


def extract_shopify_images(prod: dict, limit: int = 4) -> list:
    urls = []
    seen = set()

    for img in (prod.get("images") or []):
        src = (img.get("src") or "").strip() if isinstance(img, dict) else str(img or "").strip()
        if src.startswith("//"):
            src = "https:" + src
        if src.startswith("http") and src not in seen:
            seen.add(src)
            urls.append(src)
            if len(urls) >= limit:
                return urls

    main_img = prod.get("image")
    if isinstance(main_img, dict):
        src = (main_img.get("src") or "").strip()
        if src.startswith("//"):
            src = "https:" + src
        if src.startswith("http") and src not in seen:
            seen.add(src)
            urls.append(src)

    return urls


def add_unique_images(target_list: list, incoming: list, limit: int = 5):
    seen = set(target_list)
    for u in (incoming or []):
        if len(target_list) >= limit:
            break
        if isinstance(u, str):
            u_clean = ("https:" + u) if u.startswith("//") else u
            if u_clean.startswith("http") and u_clean not in seen:
                seen.add(u_clean)
                target_list.append(u_clean)


def parse_single_size_ml(text: str) -> int:
    t = text.lower()
    ml_matches = re.findall(r"(\d+(?:\.\d+)?)\s*ml\b", t)
    if ml_matches:
        vals = [int(round(float(m))) for m in ml_matches if 1 <= float(m) <= 500]
        if vals:
            full_vals = [v for v in vals if v >= MIN_BOTTLE_ML]
            return max(full_vals) if full_vals else min(vals)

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
            full_parsed = [v for v in parsed if v >= MIN_BOTTLE_ML]
            return max(full_parsed) if full_parsed else min(parsed)
    return -1


def resolve_variant_size_ml(title: str, var_title: str = "", price: float = 0.0) -> int:
    v_ml = parse_single_size_ml(var_title) if (var_title and var_title.lower().strip() not in ("default title", "default")) else -1
    t_ml = parse_single_size_ml(title)
    if v_ml >= MIN_BOTTLE_ML and t_ml >= MIN_BOTTLE_ML:
        return max(v_ml, t_ml)
    if v_ml > 0:
        return v_ml
    if t_ml > 0:
        return t_ml

    combined = f"{title} {var_title}"
    if not DECANT_RE.search(combined) and price >= 40:
        return 100
    return -1


def is_valid_full_bottle(title: str, var_title: str, size_ml: int, price: float, tier: str) -> bool:
    combined = f"{title} {var_title}"
    if NON_FRAGRANCE_RE.search(combined):
        return False
    if DECANT_RE.search(combined):
        return False
    if size_ml < MIN_BOTTLE_ML:
        return False
    if price < 20 or price > 3000:
        return False
    return True


def is_strict_cj_fragrance(title: str, category: str = "", adv_category: str = "") -> bool:
    cat_low = f"{category} {adv_category}".lower()
    if NON_FRAGRANCE_RE.search(title):
        return False
    if any(bad in cat_low for bad in ("watch", "eyewear", "sunglasses", "jewelry", "handbag", "apparel", "clothing", "shoe", "skin care", "hair care", "makeup", "cosmetics")):
        return False
    return True


def normalize_title(raw_title: str, house: str = "", raw_vendor: str = ""):
    raw_norm = strip_accents(raw_title)
    clean = re.sub(r"\(.*?\)|\[.*?\]", " ", raw_norm)

    if house:
        clean = re.sub(rf"\b{re.escape(strip_accents(house))}\b", " ", clean, flags=re.IGNORECASE)
    if raw_vendor:
        clean = re.sub(rf"\b{re.escape(strip_accents(raw_vendor))}\b", " ", clean, flags=re.IGNORECASE)
    for alias in BRAND_ALIASES:
        clean = re.sub(rf"\b{re.escape(alias)}\b", " ", clean, flags=re.IGNORECASE)

    clean = re.sub(
        r"\b(for\s+women|for\s+woman|for\s+her|for\s+ladies|pour\s+femme|femme|women's|womens|woman's|women|woman|ladies)\b",
        " For Her ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"\beau\s+de\s+parfum\b", " EDP ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\beau\s+de\s+toilette\b", " EDT ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\beau\s+de\s+cologne\b", " Cologne ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\b(extrait\s+de\s+parfum|parfum\s+extrait)\b", " Extrait ", clean, flags=re.IGNORECASE)

    clean = re.sub(
        r"\b(\d+(?:\.\d+)?\s*(?:ml|fl\.?\s*oz|oz)|decant|sample|travel\s*spray|vial|tester|no\s*cap|with\s*cap|damaged\s*box|unboxed|new\s*in\s*box|nib|sealed|in\s*box|no\s*box|box|flacon|splash|refillable|atomizer|spray|vaporisateur|natural|authentic|100%|for\s+(?:men|man|him)|men's|mens|unisex|pour\s+homme|by|the)\b",
        " ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"['’`/&\-–—|:,.*]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    clean = re.sub(r"\b(For Her)(?:\s+\1)+\b", r"\1", clean, flags=re.IGNORECASE)

    display_name = clean or raw_title
    slug_key = re.sub(r"[^a-z0-9]+", "-", f"{house.lower()}-{display_name.lower()}").strip("-")
    return display_name, slug_key


def get_canonical_token_sets(house: str, name: str):
    h_key = re.sub(r"[^a-z0-9]+", "-", strip_accents(house).lower()).strip("-")
    t = strip_accents(name).lower()
    t = re.sub(r"\b(for\s+women|for\s+woman|for\s+her|for\s+ladies|pour\s+femme|femme|women's|womens|woman's|women|woman|ladies)\b", " forher ", t)
    t = re.sub(r"\beau\s+de\s+parfum\b", " edp ", t)
    t = re.sub(r"\beau\s+de\s+toilette\b", " edt ", t)
    t = re.sub(r"\beau\s+de\s+cologne\b", " cologne ", t)
    t = re.sub(r"\b(extrait\s+de\s+parfum|parfum\s+extrait)\b", " extrait ", t)
    t = re.sub(r"\b(for\s+men|for\s+man|for\s+him|pour\s+homme|men's|mens|unisex|by|the|and)\b", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)

    raw_tokens = [tok for tok in t.split() if tok]
    norm_tokens = set()
    for tok in raw_tokens:
        if len(tok) > 4 and tok.endswith("s") and tok not in ("absolus", "paris", "naxos", "layton", "eros", "sauvage", "aventus", "bacchus", "pegasus", "herod", "greenley", "sedley", "percival", "haltane", "althair", "oajan", "carlisle"):
            norm_tokens.add(tok[:-1])
        else:
            norm_tokens.add(tok)

    full_sig = tuple(sorted(norm_tokens))
    conc_found = norm_tokens & CONC_TOKENS
    core_tokens = tuple(sorted(norm_tokens - CONC_TOKENS)) or full_sig
    return h_key, full_sig, core_tokens, conc_found


def merge_catalog_for_comparison(grouped_bottles: dict) -> dict:
    exact_groups = {}
    for slug, item in grouped_bottles.items():
        h_key, full_sig, core_sig, conc_set = get_canonical_token_sets(item["house"], item["name"])
        ekey = (h_key, full_sig)
        exact_groups.setdefault(ekey, []).append((slug, core_sig, conc_set))

    step1_items = []
    for (h_key, full_sig), entries in exact_groups.items():
        ordered = sorted(
            [grouped_bottles[s] for s, _, _ in entries],
            key=lambda it: (
                0 if re.search(r"\bFor Her\b", it["name"], re.I) else 1,
                len(it["name"]),
                it["id"],
            ),
        )
        keeper = ordered[0]
        combined_sizes = {}
        combined_images = []
        for src in ordered:
            add_unique_images(combined_images, src.get("images", []), limit=5)
            for s_key, s_bucket in src["sizes_map"].items():
                if s_key not in combined_sizes:
                    combined_sizes[s_key] = {
                        "ml": s_bucket["ml"],
                        "label": s_bucket["label"],
                        "isTester": s_bucket["isTester"],
                        "retail": s_bucket["retail"],
                        "offers_by_store": dict(s_bucket["offers_by_store"]),
                    }
                else:
                    dst_b = combined_sizes[s_key]
                    dst_b["retail"] = max(dst_b["retail"], s_bucket["retail"])
                    for store, offer in s_bucket["offers_by_store"].items():
                        if store not in dst_b["offers_by_store"] or offer["price"] < dst_b["offers_by_store"][store]["price"]:
                            dst_b["offers_by_store"][store] = offer

        _, _, core_sig, conc_set = get_canonical_token_sets(keeper["house"], keeper["name"])
        step1_items.append({
            "id": keeper["id"],
            "name": keeper["name"],
            "house": keeper["house"],
            "tier": keeper["tier"],
            "notes": keeper["notes"],
            "images": combined_images,
            "sizes_map": combined_sizes,
            "_h_key": h_key,
            "_core_sig": core_sig,
            "_conc_set": conc_set,
        })

    core_groups = {}
    for item in step1_items:
        core_groups.setdefault((item["_h_key"], item["_core_sig"]), []).append(item)

    merged = {}
    for (h_key, core_sig), items in core_groups.items():
        distinct_concs = set()
        for it in items:
            distinct_concs |= it["_conc_set"]

        if len(items) > 1 and len(distinct_concs) <= 1:
            ordered = sorted(
                items,
                key=lambda it: (
                    0 if not it["_conc_set"] else 1,
                    len(it["name"]),
                    it["id"],
                ),
            )
            keeper = ordered[0]
            combined_sizes = {}
            combined_images = []
            for src in ordered:
                add_unique_images(combined_images, src.get("images", []), limit=5)
                for s_key, s_bucket in src["sizes_map"].items():
                    if s_key not in combined_sizes:
                        combined_sizes[s_key] = {
                            "ml": s_bucket["ml"],
                            "label": s_bucket["label"],
                            "isTester": s_bucket["isTester"],
                            "retail": s_bucket["retail"],
                            "offers_by_store": dict(s_bucket["offers_by_store"]),
                        }
                    else:
                        dst_b = combined_sizes[s_key]
                        dst_b["retail"] = max(dst_b["retail"], s_bucket["retail"])
                        for store, offer in s_bucket["offers_by_store"].items():
                            if store not in dst_b["offers_by_store"] or offer["price"] < dst_b["offers_by_store"][store]["price"]:
                                dst_b["offers_by_store"][store] = offer

            merged[keeper["id"]] = {
                "id": keeper["id"],
                "name": keeper["name"],
                "house": keeper["house"],
                "tier": keeper["tier"],
                "notes": keeper["notes"],
                "images": combined_images,
                "sizes_map": combined_sizes,
            }
        else:
            for it in items:
                merged[it["id"]] = {
                    "id": it["id"],
                    "name": it["name"],
                    "house": it["house"],
                    "tier": it["tier"],
                    "notes": it["notes"],
                    "images": it["images"],
                    "sizes_map": it["sizes_map"],
                }

    return merged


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
    token = os.environ.get("CJ_PERSONAL_TOKEN", "").strip()
    company_id = os.environ.get("CJ_COMPANY_ID", "").strip()
    website_id = os.environ.get("CJ_WEBSITE_ID", "").strip()
    advertiser_raw = os.environ.get("CJ_ADVERTISER_IDS", "").strip()

    print(f"[CJ API] Secrets present -> token={bool(token)}, company_id={bool(company_id)}, website_id={bool(website_id)}, advertisers='{advertiser_raw}'")
    if not token or not company_id or not website_id:
        print("[CJ API] Missing credentials; skipping CJ sync. Make sure CJ_PERSONAL_TOKEN, CJ_COMPANY_ID, CJ_WEBSITE_ID are passed in workflow env.")
        return [], []

    advertiser_ids = [a.strip() for a in advertiser_raw.split(",") if a.strip().isdigit()]
    targets = advertiser_ids if advertiser_ids else [""]

    bottles = []
    decants = []
    keywords_list = ["eau de parfum", "eau de toilette", "parfum", "cologne", "extrait", "spray", "creed", "aventus"]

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
                totalCount
                resultList {{
                  title
                  brand
                  imageLink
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
                print(f"[CJ API][{adv_id or 'ALL'}] Query '{kw}' HTTP failed: {exc}")
                continue

            if data.get("errors"):
                print(f"[CJ API][{adv_id or 'ALL'}] GraphQL error on '{kw}': {data['errors']}")
                continue

            products_node = (data.get("data") or {}).get("products") or {}
            results = products_node.get("resultList") or []
            if kw == keywords_list[0]:
                print(f"[CJ API][{adv_id or 'ALL'}] Sample '{kw}' totalCount={products_node.get('totalCount')}, returned={len(results)}")

            for item in results:
                title = (item.get("title") or "").strip()
                raw_brand = (item.get("brand") or "").strip()
                house = resolve_house(raw_brand, title)
                category = (((item.get("googleProductCategory") or {}).get("name")) or "").strip()
                adv_category = (item.get("advertiserCategory") or "").strip()
                link = (((item.get("linkCode") or {}).get("clickUrl")) or "").strip()
                adv_name = (item.get("advertiserName") or "").strip()
                img_link = (item.get("imageLink") or "").strip()
                images = [img_link] if img_link.startswith("http") else []

                store_name = normalize_cj_store_name(adv_name, link, adv_id)
                if not link.startswith("http"):
                    if store_name == "Jomashop":
                        link = "https://www.dpbolvw.net/click-101227765-15095646"
                    elif store_name == "FragranceShop":
                        link = "https://www.tkqlhce.com/s-101227765-16942205"
                    else:
                        continue

                if not title or not is_strict_cj_fragrance(title, category, adv_category):
                    continue

                try:
                    reg_price = float(((item.get("price") or {}).get("amount")) or 0)
                    sale_price = float(((item.get("salePrice") or {}).get("amount")) or 0)
                except ValueError:
                    continue

                price = sale_price if 0 < sale_price < reg_price else reg_price
                if price <= 0 or price > 3000:
                    continue

                size_ml = resolve_variant_size_ml(title, "", price)
                if size_ml <= 0:
                    continue

                tier = classify_tier(house)
                is_tester = "tester" in title.lower()
                clean_name, slug = normalize_title(title, house, raw_brand)

                if 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
                    decants.append({
                        "slug": f"decant-{slug}",
                        "house": house,
                        "name": clean_name,
                        "notes": ["CJ Verified"],
                        "images": images,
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
                        "notes": ["Verified Stock"],
                        "images": images,
                        "size_ml": size_ml,
                        "is_tester": is_tester,
                        "retail": retail,
                        "offer": {
                            "store": store_name,
                            "price": round(price, 2),
                            "isAffiliate": True,
                            "badge": "Partner",
                            "url": link,
                        }
                    })
                    adv_bottles += 1
            time.sleep(0.35)

        print(f"[CJ API][Advertiser {adv_id or 'ALL'}] Collected {adv_bottles} fragrances & {adv_decants} samples")

    print(f"[CJ API Total] Collected {len(bottles)} full bottles and {len(decants)} samples")
    return bottles, decants


def _process_shopify_product(prod: dict, cfg: dict, fx_multiplier: float, bottles: list, decants: list):
    title = (prod.get("title") or "").strip()
    if not title or NON_FRAGRANCE_RE.search(title):
        return

    raw_vendor = (prod.get("vendor") or "").strip()
    house = resolve_house(raw_vendor, title)
    handle = (prod.get("handle") or "").strip()
    tags_raw = prod.get("tags", [])
    if isinstance(tags_raw, str):
        tags_raw = [x.strip() for x in tags_raw.split(",")]
    notes = clean_shopify_tags(tags_raw)
    prod_images = extract_shopify_images(prod, limit=4)
    product_url = build_store_url(cfg, handle)
    tier = classify_tier(house)

    for var in (prod.get("variants") or []):
        if not var.get("available", False):
            continue
        try:
            raw_price = float(var.get("price", 0))
            raw_compare_at = float(var.get("compare_at_price") or 0)
        except (ValueError, TypeError):
            continue

        # Shopify /products/{handle}.js returns prices in cents (integers) while /products.json returns dollar strings
        if isinstance(var.get("price"), int) and raw_price >= 500:
            raw_price = raw_price / 100.0
        if isinstance(var.get("compare_at_price"), int) and raw_compare_at >= 500:
            raw_compare_at = raw_compare_at / 100.0

        price = round(raw_price * fx_multiplier, 2)
        compare_at = round(raw_compare_at * fx_multiplier, 2)

        var_title = (var.get("title") or "").strip()
        combined_text = f"{title} {var_title}".lower()
        size_ml = resolve_variant_size_ml(title, var_title, price)
        if size_ml <= 0:
            continue

        is_tester = "tester" in combined_text
        clean_name, slug = normalize_title(title, house, raw_vendor)

        if (1 <= size_ml <= MAX_DECANT_ML or DECANT_RE.search(combined_text)) and 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
            decants.append({
                "slug": f"decant-{slug}",
                "house": house,
                "name": clean_name,
                "notes": notes,
                "images": prod_images,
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
                "notes": notes,
                "images": prod_images,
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


def fetch_shopify_via_sitemap_fallback(cfg: dict, fx_multiplier: float, bottles: list, decants: list):
    """Fallback for Shopify stores (like Venba/FragranceLord/HDYS) when /products.json is disabled or blocked."""
    handles = []
    seen = set()
    sitemap_candidates = [
        f"https://{cfg['domain']}/sitemap_products_1.xml?from=1&to=9999999999999",
        f"https://{cfg['domain']}/sitemap.xml",
    ]
    for sm_url in sitemap_candidates:
        try:
            sm_bytes = _read_url_bytes(sm_url, timeout=20)
            root = ET.fromstring(sm_bytes)
            sub_urls = [
                (el.text or "").strip()
                for el in root.iter()
                if el.tag.endswith("loc") and "sitemap_products" in (el.text or "").lower()
            ]
            xml_docs = [sm_bytes]
            for s_u in sub_urls[:3]:
                try:
                    xml_docs.append(_read_url_bytes(s_u, timeout=20))
                except Exception:
                    pass
            for doc in xml_docs:
                r = ET.fromstring(doc)
                for el in r.iter():
                    if el.tag.endswith("loc"):
                        loc = (el.text or "").strip()
                        m = re.search(r"/products/([^/?#]+)", loc)
                        if m and m.group(1) not in seen:
                            seen.add(m.group(1))
                            handles.append(m.group(1))
            if handles:
                break
        except Exception as exc:
            print(f"[{cfg['name']}] Sitemap fallback {sm_url} failed: {exc}")

    if not handles:
        return

    print(f"[{cfg['name']}] Using product-handle fallback ({len(handles)} handles found, scanning up to 350)...")
    for h in handles[:350]:
        for ep in (f"https://{cfg['domain']}/products/{h}.js", f"https://{cfg['domain']}/products/{h}.json"):
            try:
                raw = _read_url_bytes(ep, timeout=15).decode("utf-8")
                obj = json.loads(raw)
                prod = obj.get("product") if isinstance(obj, dict) and "product" in obj else obj
                if isinstance(prod, dict) and prod.get("title"):
                    _process_shopify_product(prod, cfg, fx_multiplier, bottles, decants)
                    break
            except Exception:
                continue
        time.sleep(0.15)


def fetch_shopify_store(store_key: str, cfg: dict, cad_to_usd: float = 0.701):
    bottles = []
    decants = []
    fx_multiplier = cad_to_usd if cfg.get("currency") == "CAD" else 1.0
    preferred_endpoint = None

    for page in range(1, 45):
        candidates = (
            [preferred_endpoint.format(page=page)]
            if preferred_endpoint
            else [
                f"https://{cfg['domain']}/products.json?limit=250&page={{page}}",
                f"https://{cfg['domain']}/collections/all/products.json?limit=250&page={{page}}",
            ]
        )
        data = None
        for tmpl in candidates:
            url = tmpl.format(page=page)
            try:
                req = urllib.request.Request(url, headers=BROWSER_HEADERS)
                with urllib.request.urlopen(req, timeout=25) as resp:
                    parsed = json.loads(resp.read().decode("utf-8"))
                    if parsed and "products" in parsed:
                        data = parsed
                        preferred_endpoint = tmpl
                        break
            except Exception as exc:
                if page == 1:
                    print(f"[{cfg['name']}] Endpoint {url} failed: {exc}")
                time.sleep(0.5)

        if not data:
            break

        products = data.get("products", [])
        if not products:
            break

        for prod in products:
            _process_shopify_product(prod, cfg, fx_multiplier, bottles, decants)
        time.sleep(0.25)

    if len(bottles) == 0 and len(decants) == 0:
        fetch_shopify_via_sitemap_fallback(cfg, fx_multiplier, bottles, decants)

    print(f"[{cfg['name']}] Collected {len(bottles)} full bottles & {len(decants)} samples")
    return bottles, decants


def _parse_feed_rows(feed_url: str, store_cfg: dict):
    bottles = []
    decants = []
    try:
        raw = _read_url_bytes(feed_url, timeout=30).decode("utf-8", errors="replace")
    except Exception as exc:
        print(f"[{store_cfg['name']}] Affiliate feed fetch failed: {exc}")
        return bottles, decants

    rows = []
    if raw.lstrip().startswith("<"):
        try:
            root = ET.fromstring(raw)
            for item in root.iter():
                if item.tag.endswith(("item", "entry", "product")):
                    row = {}
                    for child in item:
                        tag = child.tag.split("}")[-1].lower()
                        row[tag] = (child.text or "").strip()
                    if row.get("title") or row.get("name"):
                        rows.append(row)
        except Exception as exc:
            print(f"[{store_cfg['name']}] XML feed parse error: {exc}")
    else:
        reader = csv.DictReader(io.StringIO(raw))
        for r in reader:
            rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in r.items()})

    for r in rows:
        title = r.get("title") or r.get("name") or r.get("product_name") or ""
        raw_brand = r.get("brand") or r.get("manufacturer") or r.get("vendor") or ""
        link = r.get("link") or r.get("url") or r.get("buy_url") or store_cfg["default_url"]
        img = r.get("image_link") or r.get("image") or r.get("image_url") or ""
        avail = (r.get("availability") or "in stock").lower()
        if "out of stock" in avail or not title:
            continue

        price_raw = r.get("sale_price") or r.get("price") or ""
        m_price = re.search(r"(\d+(?:\.\d+)?)", price_raw.replace(",", ""))
        if not m_price:
            continue
        price = float(m_price.group(1))

        reg_raw = r.get("price") or ""
        m_reg = re.search(r"(\d+(?:\.\d+)?)", reg_raw.replace(",", ""))
        reg_price = float(m_reg.group(1)) if m_reg else price

        house = resolve_house(raw_brand, title)
        tier = classify_tier(house)
        size_ml = resolve_variant_size_ml(title, "", price)
        if size_ml <= 0:
            continue

        is_tester = "tester" in title.lower()
        clean_name, slug = normalize_title(title, house, raw_brand)
        images = [img] if img.startswith("http") else []

        if 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
            decants.append({
                "slug": f"decant-{slug}",
                "house": house,
                "name": clean_name,
                "notes": ["Verified Stock"],
                "images": images,
                "option": {
                    "ml": size_ml,
                    "label": f"{size_ml}ml Sample",
                    "price": round(price, 2),
                    "store": store_cfg["name"],
                    "isAffiliate": True,
                    "url": link,
                }
            })
        elif is_valid_full_bottle(title, "", size_ml, price, tier):
            bottles.append({
                "slug": slug,
                "name": clean_name,
                "house": house,
                "tier": tier,
                "notes": ["Verified Stock"],
                "images": images,
                "size_ml": size_ml,
                "is_tester": is_tester,
                "retail": round(reg_price) if reg_price > price else round(price * 1.32),
                "offer": {
                    "store": store_cfg["name"],
                    "price": round(price, 2),
                    "isAffiliate": True,
                    "badge": "Partner",
                    "url": link,
                }
            })

    return bottles, decants


def _extract_html_products(html_text: str) -> list:
    """Extracts product title, brand, price, availability, and image from JSON-LD or OpenGraph/Microdata tags."""
    found = []
    for match in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html_text, re.I | re.S):
        blob = match.group(1).strip()
        try:
            data = json.loads(blob)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if "@graph" in node and isinstance(node["@graph"], list):
                    stack.extend(node["@graph"])
                ntype = str(node.get("@type", "")).lower()
                if "product" in ntype:
                    found.append(node)

    if found:
        return found

    # Fallback: OpenGraph / Meta product tags (used by BigCommerce / Magento / custom storefronts)
    title_m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html_text, re.I)
    price_m = re.search(r'<meta[^>]+(?:property|name)=["\'](?:product:price:amount|og:price:amount|twitter:data1)["\'][^>]+content=["\']\$?(\d+(?:\.\d+)?)["\']', html_text, re.I)
    if not price_m:
        price_m = re.search(r'itemprop=["\']price["\'][^>]+content=["\']\$?(\d+(?:\.\d+)?)["\']', html_text, re.I)
    img_m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html_text, re.I)

    if title_m and price_m:
        found.append({
            "name": html.unescape(title_m.group(1)).strip(),
            "brand": "",
            "image": img_m.group(1).strip() if img_m else "",
            "offers": {"price": price_m.group(1), "availability": "InStock"},
        })
    return found


def fetch_non_shopify_stores():
    bottles = []
    decants = []

    for scfg in NON_SHOPIFY_STORES:
        feed_url = os.environ.get(scfg["feed_env"], "").strip()
        if feed_url.startswith("http"):
            fb, fd = _parse_feed_rows(feed_url, scfg)
            print(f"[{scfg['name']}] Feed collected {len(fb)} full bottles & {len(fd)} samples")
            bottles.extend(fb)
            decants.extend(fd)
            continue

        store_b = 0
        store_d = 0
        product_urls = []
        seen_urls = set()

        for sm_url in scfg["sitemaps"]:
            try:
                sm_bytes = _read_url_bytes(sm_url, timeout=20)
                sm_root = ET.fromstring(sm_bytes)
                child_sitemaps = [
                    (el.text or "").strip()
                    for el in sm_root.iter()
                    if el.tag.endswith("loc") and (el.text or "").strip().endswith((".xml", ".xml.gz"))
                ]
                if child_sitemaps:
                    prioritized = sorted(
                        child_sitemaps,
                        key=lambda u: (0 if any(k in u.lower() for k in ("product", "fragrance", "perfume")) else 1, u),
                    )
                    for c_url in prioritized[:4]:
                        try:
                            c_bytes = _read_url_bytes(c_url, timeout=20)
                            c_root = ET.fromstring(c_bytes)
                            for el in c_root.iter():
                                if el.tag.endswith("loc"):
                                    loc = (el.text or "").strip()
                                    if loc not in seen_urls and not loc.endswith((".xml", ".xml.gz")) and any(inc in loc.lower() for inc in scfg["url_include"]):
                                        seen_urls.add(loc)
                                        product_urls.append(loc)
                                        if len(product_urls) >= 120:
                                            break
                        except Exception:
                            continue
                        if len(product_urls) >= 120:
                            break
                else:
                    for el in sm_root.iter():
                        if el.tag.endswith("loc"):
                            loc = (el.text or "").strip()
                            if loc not in seen_urls and not loc.endswith((".xml", ".xml.gz")) and any(inc in loc.lower() for inc in scfg["url_include"]):
                                seen_urls.add(loc)
                                product_urls.append(loc)
                                if len(product_urls) >= 120:
                                    break
                if product_urls:
                    break
            except Exception as exc:
                print(f"[{scfg['name']}] Sitemap {sm_url} failed: {exc}")

        if not product_urls:
            print(f"[{scfg['name']}] No product URLs parsed from sitemaps (likely Cloudflare 403); add {scfg['feed_env']} secret for full feed")
            continue

        for p_url in product_urls[:120]:
            try:
                html_text = _read_url_bytes(p_url, timeout=15).decode("utf-8", errors="ignore")
                prods = _extract_html_products(html_text)
                for p in prods:
                    title = str(p.get("name") or "").strip()
                    brand_obj = p.get("brand")
                    raw_brand = brand_obj.get("name", "") if isinstance(brand_obj, dict) else str(brand_obj or "")
                    img_obj = p.get("image")
                    images = img_obj[:3] if isinstance(img_obj, list) else ([img_obj] if isinstance(img_obj, str) and img_obj else [])
                    offers = p.get("offers")
                    offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])

                    for off in offer_list:
                        if not isinstance(off, dict):
                            continue
                        avail = str(off.get("availability") or "").lower()
                        if "outofstock" in avail or "out_of_stock" in avail:
                            continue
                        try:
                            price = float(str(off.get("price") or "0").replace("$", "").replace(",", ""))
                        except (ValueError, TypeError):
                            continue
                        if price <= 0:
                            continue

                        house = resolve_house(raw_brand, title)
                        tier = classify_tier(house)
                        size_ml = resolve_variant_size_ml(title, "", price)
                        if size_ml <= 0:
                            continue
                        clean_name, slug = normalize_title(title, house, raw_brand)
                        is_tester = "tester" in title.lower()

                        if 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
                            decants.append({
                                "slug": f"decant-{slug}",
                                "house": house,
                                "name": clean_name,
                                "notes": ["Verified Stock"],
                                "images": images,
                                "option": {
                                    "ml": size_ml,
                                    "label": f"{size_ml}ml Decant",
                                    "price": round(price, 2),
                                    "store": scfg["name"],
                                    "isAffiliate": scfg["is_affiliate"],
                                    "url": p_url,
                                }
                            })
                            store_d += 1
                        elif is_valid_full_bottle(title, "", size_ml, price, tier):
                            bottles.append({
                                "slug": slug,
                                "name": clean_name,
                                "house": house,
                                "tier": tier,
                                "notes": ["Verified Stock"],
                                "images": images,
                                "size_ml": size_ml,
                                "is_tester": is_tester,
                                "retail": round(price * 1.32),
                                "offer": {
                                    "store": scfg["name"],
                                    "price": round(price, 2),
                                    "isAffiliate": scfg["is_affiliate"],
                                    "badge": scfg["badge"],
                                    "url": p_url,
                                }
                            })
                            store_b += 1
                time.sleep(0.2)
            except Exception:
                continue

        print(f"[{scfg['name']}] Sitemap/HTML collected {store_b} full bottles & {store_d} samples")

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

    ns_b, ns_d = fetch_non_shopify_stores()
    all_bottles.extend(ns_b)
    all_decants.extend(ns_d)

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
                "images": [],
                "sizes_map": {},
            }

        add_unique_images(grouped_bottles[slug]["images"], entry.get("images", []), limit=5)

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

    grouped_bottles = merge_catalog_for_comparison(grouped_bottles)

    final_fragrances = []
    store_offer_counts = {s: 0 for s in ALL_17_STORES}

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

            for off in offers:
                st_name = off["store"]
                store_offer_counts[st_name] = store_offer_counts.get(st_name, 0) + 1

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
                "images": frag.get("images", []),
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
                "images": [],
                "options_map": {},
            }
        add_unique_images(grouped_decants[slug]["images"], d.get("images", []), limit=4)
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
                "images": dec.get("images", []),
                "options": opts,
            })

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)

    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "totalFragrances": len(final_fragrances),
        "totalDecants": len(final_decants),
        "storeCounts": store_offer_counts,
        "fragrances": final_fragrances,
        "decants": final_decants,
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))

    print("\n=== 17-STORE COVERAGE REPORT ===")
    for st in ALL_17_STORES:
        cnt = store_offer_counts.get(st, 0)
        status = "OK" if cnt > 0 else "0 OFFERS (See log above)"
        print(f"  - {st:<24}: {cnt:>5} offers [{status}]")
    print(f"Saved {len(final_fragrances)} full bottles and {len(final_decants)} decants to {OUTPUT_FILE}")


if __name__ == "__main__":
    build_catalog()
