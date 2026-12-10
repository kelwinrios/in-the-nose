import csv
import math
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
from collections import deque, Counter
from urllib.robotparser import RobotFileParser
import gzip
import io
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from jomashop_storefront import AFFILIATE_URL as JOMASHOP_AFFILIATE_URL, ORIGIN as JOMASHOP_ORIGIN, fetch_fragrances, verified_coupon

with open(os.path.join(os.path.dirname(__file__), "catalog_aliases.json"), encoding="utf-8") as alias_file:
    CATALOG_ALIASES = json.load(alias_file)

OUTPUT_FILE = "catalog.json"
HISTORY_FILE = "price_history.json"
IDENTITY_FILE = "product_identities.json"
IDENTITIES = {}
DEGRADED = set()
OBSERVED_SOURCE_KEYS = set()
STALE_MAX_HOURS = 48
# Confirmed deodorant variants from the existing catalog; never restore them.
BLOCKED_SOURCE_KEYS = {"PerfumeOnline:47468802670814", "PerfumeOnline:47468705153246"}
CONTAMINATED_HISTORY_KEYS = {"xerjoff-erba-pura:100_retail", "xerjoff-1861-renaissance:100_retail"}
NOW = ""
MIN_BOTTLE_ML = 30
MAX_DECANT_ML = 15

ALL_VETTED_STORES = [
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
    "Maple Prime",
    "Scent Syndicate",
    "Lugxery",
    "BeautyLIV",
    "Twisted Lily",
    "Arvella Fragrance",
    "Sensa Beauty",
    "Nose Paris",
]

BOT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; InTheNoseCatalogSync/1.0; +https://inthenose.co)",
    "Accept": "application/json,*/*;q=0.8",
}

BROWSER_FALLBACK_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; InTheNoseCatalogSync/1.0; +https://inthenose.co)",
    "Accept": "application/json,text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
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
    "mapleprime": {
        "name": "Maple Prime",
        "domain": "mapleprime.com",
        "is_affiliate": True,
        "badge": "5% Off Link",
        "url_template": "https://mapleprime.com/collections/all?bg_ref=nyJjjTRgks&utm_source=Kelwin%20Rios&utm_medium=affiliate&utm_campaign=Maple%20Prime%20Affiliate%20Program",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "scentsyndicate": {
        "name": "Scent Syndicate",
        "domain": "www.scentsyndicate.com",
        "is_affiliate": False,
        "badge": "Vetted",
        "url_template": "https://www.scentsyndicate.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "sensabeauty": {
        "name": "Sensa Beauty",
        "domain": "sensabeauty.com",
        "require_perfume_type": True,
        "is_affiliate": False,
        "badge": "Store",
        "url_template": "https://sensabeauty.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "twistedlily": {
        "name": "Twisted Lily",
        "domain": "twistedlily.com",
        "is_affiliate": False,
        "badge": "Store",
        "url_template": "https://twistedlily.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "arvellafragrance": {
        "name": "Arvella Fragrance",
        "domain": "arvellafragrance.com",
        "is_affiliate": False,
        "badge": "Store",
        "url_template": "https://arvellafragrance.com",
        "append_to_product": False,
        "shopify": True,
        "currency": "USD",
    },
    "lugxery": {
        "name": "Lugxery",
        "domain": "lugxery.com",
        "is_affiliate": False,
        "badge": "Store",
        "url_template": "https://lugxery.com",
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
        "domain": "www.venbafragrance.com",
        "is_affiliate": False,
        "badge": "Vetted",
        "url_template": "https://www.venbafragrance.com",
        "append_to_product": False,
        "shopify": False,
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

FEED_ONLY_STORES = [
    {"name": "Venba Fragrance", "feed_env": "VENBA_FEED_URL", "default_url": "https://www.venbafragrance.com"},
    {"name": "Jomashop", "feed_env": "JOMASHOP_FEED_URL", "default_url": "https://www.jomashop.com"},
    {"name": "MaxAroma", "feed_env": "MAXAROMA_FEED_URL", "default_url": "https://www.maxaroma.com"},
    {"name": "The Perfume Spot", "feed_env": "THEPERFUMESPOT_FEED_URL", "default_url": "https://theperfumespot.com"},
    {"name": "EdiscountPerfumes", "feed_env": "EDISCOUNTPERFUMES_FEED_URL", "default_url": "https://ediscountperfumes.com"},
    {"name": "Fragrance.com", "feed_env": "FRAGRANCECOM_FEED_URL", "default_url": "https://www.fragrance.com"},
]

PUBLIC_STORES = [
    {"name": "BeautyLIV", "domain": "www.beautyliv.com",
     "default_url": "https://www.beautyliv.com", "url_include": ("/product/",),
     "sitemaps": ["https://www.beautyliv.com/sitemap.xml"], "product_limit": 150,
     "discovery_paths": ("/fragrance", "/niche")},

    {"name": "Venba Fragrance", "domain": "www.venbafragrance.com",
     "default_url": "https://www.venbafragrance.com",
     "sitemaps": ["https://www.venbafragrance.com/sitemap.xml"],
     "url_include": ("/products/",), "shopify_product_pages": True, "product_limit": 60},

    {"name": "MaxAroma", "domain": "www.maxaroma.com", "default_url": "https://www.maxaroma.com", "sitemaps": ["https://www.maxaroma.com/sitemap.xml"], "url_include": ("/product", ".html", "/perfume/")},
    {
        "name": "The Perfume Spot",
        "domain": "theperfumespot.com",
        "sitemaps": ["https://theperfumespot.com/xmlsitemap.php?type=products&page=1"],
        "product_sitemaps_only": True,
        "url_include": ("-edp-", "-edt-", "-edc-", "-parfum-", "-cologne-", "-extrait-"),
        "default_url": "https://theperfumespot.com",
    },
    {
        "name": "EdiscountPerfumes",
        "domain": "ediscountperfumes.com",
        "sitemaps": ["https://ediscountperfumes.com/xmlsitemap.php?type=products&page=1"],
        "product_sitemaps_only": True,
        "url_include": ("/",),
        "default_url": "https://ediscountperfumes.com",
    },
    {
        "name": "Fragrance.com",
        "domain": "www.fragrance.com",
        "sitemaps": ["https://www.fragrance.com/sitemap.xml", "https://www.fragrance.com/sitemap_index.xml"],
        "url_include": ("/product/", "/cologne/", "/perfume/"),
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
    "fragflex", "perfumeonline", "aura fragrance", "venba fragrance", "sensa beauty",
    "fragrance nevaeh", "fragrancelord", "scentsangel", "jomashop",
    "fragranceshop", "the perfume spot", "maxaroma", "fragrance.com",
    "ediscountperfumes", "maple prime", "scent syndicate", "scent syndicate llc", "scentsyndicate", "fragrance house", "designer house",
    "default", "warehouse", "store", "perfume", "fragrance", "niche"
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
    r"cape|blazer|jacket|coat|parka|trench|gown|dress|skirt|trousers|pants|jeans|shorts|jumpsuit|suit|shirt|blouse|sweater|cardigan|hoodie|pullover|"
    r"watch|watches|automatic|quartz|chronograph|dial|strap|bracelet|sunglasses|eyeglasses|eyewear|polarized|"
    r"handbag|wallet|tote|crossbody|backpack|pouch|clutch|belt|ballpoint|fountain|ring|necklace|earrings|pendant|cufflinks|bangle|"
    r"shoe|sneaker|boot|loafer|sandal|scarf|tie|hat|"
    r"gift\s*set|lotion|cream|serum|cleanser|moisturizer|sunscreen|spf|shampoo|conditioner|mascara|"
    r"lipstick|lip\s*gloss|foundation|concealer|blush|eyeshadow|eyeliner|deodorant|aftershave|after\s*shave|"
    r"shower\s*gel|body\s*wash|body\s*spray|body\s*mist|hair\s*mist|candle|diffuser|soap|powder|balm|empty\s*bottle|refill\s*cartridge"
    r")\b",
    re.IGNORECASE,
)

CJ_NON_FRAGRANCE_RE = re.compile(
    r"\b("
    r"watch|watches|automatic|quartz|chronograph|stainless\s*steel|dial|bezel|case\s*size|"
    r"\d{2}\s*mm\b|sunglasses|eyeglasses|eyewear|polarized|aviator|cat\s*eye|frames|"
    r"handbag|wallet|tote|crossbody|backpack|pouch|clutch|belt|fountain\s*pen|ballpoint|"
    r"ring|necklace|earrings|pendant|cufflinks|bangle|bracelet|"
    r"shoe|sneaker|boot|loafer|sandal|scarf|tie|hat|hoodie|sweater|jacket|coat|dress|shirt|"
    r"lotion|cream|serum|cleanser|moisturizer|sunscreen|shampoo|conditioner|mascara|lipstick|"
    r"deodorant|aftershave|after\s*shave|shower\s*gel|body\s*wash|body\s*spray|body\s*mist|candle|diffuser|soap|balm"
    r")\b",
    re.IGNORECASE,
)

CJ_FRAGRANCE_WORD_RE = re.compile(
    r"\b(eau\s+de\s+parfum|eau\s+de\s+toilette|eau\s+de\s+cologne|extrait\s+de\s+parfum|parfum\s+extrait|parfum|cologne|fragrance|edp|edt|edc|extrait)\b",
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


def _read_url_bytes(url: str, timeout: int = 25, headers: dict = None) -> bytes:
    req = urllib.request.Request(url, headers=headers or BOT_HEADERS)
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


BRAND_ALIASES.update({"kayali":"Kayali", "afnan":"Afnan", "marc antoine barrois":"Marc Antoine Barrois", "atelier des ors":"Atelier des Ors", "ateliers des ors":"Atelier des Ors", "goldfield & banks":"Goldfield & Banks", "goldfield and banks":"Goldfield & Banks", "d'annam":"D'Annam", "dusita":"Dusita", "parfums dusita":"Dusita"})
NICHE_BRANDS.update({"atelier des ors", "goldfield & banks", "d'annam", "dusita"})

PREORDER_RE = re.compile(r"\bpre[\s-]*order(?:s|ed)?\b|\bcoming soon\b", re.I)
UNBOXED_RE = re.compile(r"\b(?:unboxed|no\s+box|without\s+box|damaged\s+box|no\s+cap|without\s+cap|no\s+cellophane)\b", re.I)
INVALID_CONDITION_RE = re.compile(r"\b(?:used|partial|pre-owned|preowned|refill|empty bottle)\b", re.I)

def excluded_condition(title, variant=""):
    text = title + " " + variant
    return bool(PREORDER_RE.search(text) or INVALID_CONDITION_RE.search(text) or (UNBOXED_RE.search(text) and not re.search(r"\btester\b", text, re.I)))

def house_alias(house):
    tokens = re.findall(r"[a-z0-9]+", strip_accents(house).casefold())
    key = "".join(token for token in tokens if token != "and")
    return CATALOG_ALIASES["houses"].get(key)


def resolve_house(raw_vendor: str, raw_title: str = "") -> str:
    v_clean = strip_accents(raw_vendor).strip()
    v_low = v_clean.lower()
    if canonical := house_alias(v_clean):
        return canonical
    if v_low in BRAND_ALIASES:
        return BRAND_ALIASES[v_low]
    for h in KNOWN_HOUSES:
        if v_low == h.lower():
            return BRAND_ALIASES.get(h.lower(), h.title() if h.islower() else h)

    t_clean = strip_accents(raw_title).lower()
    # Inspiration references are not the manufacturer.
    t_clean = re.split(r"\([^)]*(?:twist|clone|inspired|type)[^)]*\)|\b(?:inspired by|type perfume)\b", t_clean, maxsplit=1)[0]
    if v_clean and v_low not in STORE_VENDOR_NAMES and re.search(r"\b(?:twist|clone|inspired by)\b", raw_title, re.I):
        return v_clean
    for h in sorted(set(KNOWN_HOUSES) | set(BRAND_ALIASES), key=len, reverse=True):
        if re.search(rf"\b{re.escape(h.lower())}\b", t_clean):
            return BRAND_ALIASES.get(h.lower(), h.title() if h.islower() else h)

    if re.match(r"^(?:absolu\s+)?aventus(?:\s|$)", t_clean) and (not v_clean or v_low in STORE_VENDOR_NAMES):
        return "Creed"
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


def is_product_photo(url: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
        path = urllib.parse.unquote(parsed.path).lower()
        filename = re.sub(r"[^a-z0-9]", "", path.rsplit("/", 1)[-1])
        if parsed.scheme != "https" or not parsed.hostname:
            return False
    except ValueError:
        return False
    if re.search(r"comingsoon|comesoon|imagecoming|placeholder|noimage|nophoto|imagenotavailable|imageunavailable|defaultimage|travelsprayvail|decantforperfumefragrance", filename):
        return False
    return not (parsed.hostname == "www.fragranceshop.com" and path.endswith("/ics.png"))


def extract_shopify_images(prod: dict, limit: int = 4) -> list:
    urls = []
    seen = set()

    for img in (prod.get("images") or []):
        src = (img.get("src") or "").strip() if isinstance(img, dict) else str(img or "").strip()
        if src.startswith("//"):
            src = "https:" + src
        if is_product_photo(src) and src not in seen:
            seen.add(src)
            urls.append(src)
            if len(urls) >= limit:
                return urls

    main_img = prod.get("image")
    if isinstance(main_img, dict):
        src = (main_img.get("src") or "").strip()
        if src.startswith("//"):
            src = "https:" + src
        if is_product_photo(src) and src not in seen:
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
            if is_product_photo(u_clean) and u_clean not in seen:
                seen.add(u_clean)
                target_list.append(u_clean)


def parse_single_size_ml(text: str) -> int:
    t = text.lower()
    ml_matches = re.findall(r"(\d+(?:\.\d+)?)\s*ml\b", t)
    if ml_matches:
        vals = [float(m) if not float(m).is_integer() else int(float(m)) for m in ml_matches if 1 <= float(m) <= 500]
        if vals:
            full_vals = [v for v in vals if v >= MIN_BOTTLE_ML]
            return max(full_vals) if full_vals else min(vals)

    oz_matches = re.findall(r"(\d+(?:\.\d+)?)\s*(?:fl\.?\s*)?oz\b", t)
    if oz_matches:
        mapping = {
            0.03: 1, 0.05: 1.48, 0.07: 2.07, 0.10: 2.96, 0.17: 5, 0.27: 8,
            0.33: 10, 0.34: 10, 0.5: 15, 0.67: 20,
            1.0: 30, 1.7: 50, 2.0: 60, 2.5: 75, 3.0: 90,
            3.3: 100, 3.4: 100, 4.2: 125, 5.0: 150, 6.7: 200, 6.8: 200
        }
        parsed = []
        for raw_oz in oz_matches:
            oz = float(raw_oz)
            matched = None
            for k, v in mapping.items():
                if abs(oz - k) < 0.00001:
                    matched = v
                    break
            parsed.append(matched if matched is not None else round(oz * 29.5735, 2))
        if parsed:
            full_parsed = [v for v in parsed if v >= MIN_BOTTLE_ML]
            return max(full_parsed) if full_parsed else min(parsed)
    return -1


def resolve_variant_size_ml(title: str, var_title: str = "", price: float = 0.0) -> int:
    v_ml = parse_single_size_ml(var_title) if (var_title and var_title.lower().strip() not in ("default title", "default")) else -1
    t_ml = parse_single_size_ml(title)
    if v_ml > 0:
        return v_ml
    if t_ml > 0:
        return t_ml

    return -1


def unsupported_format(text):
    return bool(re.search(r"\b(?:deo(?:dorant)?(?:\s*[- ]?\s*(?:spray|stick|roll[- ]?on))?|anti[- ]?perspirant|hair[-\s]*(?:spray|perfume|fragrance|mist|care|mask|masque)|body\s*(?:spray|mist|perfume|fragrance|lotion|cream|wash)|after[- ]?shave|shower\s*gel|perfume oil|fragrance oil|body oil|oil body|gift set|discovery set|sample set|pack of carded samples|multi[- ]pack)\b|\b\d+\s*(?:pcs?|pieces?)\b|\b\d+\s*[x×]\s*\d+(?:\.\d+)?\s*ml\b|\b\d+(?:\.\d+)?\s*ml\s*[x×]\s*\d+\b", text, re.I))


def is_valid_full_bottle(title: str, var_title: str, size_ml: int, price: float, tier: str) -> bool:
    combined = f"{title} {var_title}"
    if excluded_condition(title, var_title) or unsupported_format(combined): return False
    if re.search(r"\b(?:used|partial|pre-owned|preowned|refill)\b", combined, re.I):
        return False
    if NON_FRAGRANCE_RE.search(combined):
        return False
    if DECANT_RE.search(var_title) or (DECANT_RE.search(title) and parse_single_size_ml(var_title) < MIN_BOTTLE_ML):
        return False
    if size_ml < MIN_BOTTLE_ML:
        return False
    if not math.isfinite(price) or price <= 0 or price > 3000:
        return False
    return True


def is_strict_cj_fragrance(title: str) -> bool:
    if not title:
        return False
    if NON_FRAGRANCE_RE.search(title) or CJ_NON_FRAGRANCE_RE.search(title):
        return False
    return bool(CJ_FRAGRANCE_WORD_RE.search(title) or (re.search(r"\baventus\b", title, re.I) and parse_single_size_ml(title) > 0))


def _legacy_normalize_title(raw_title: str, house: str = "", raw_vendor: str = ""):
    raw_norm = strip_accents(raw_title)
    raw_norm = re.sub(r"\b(?:for\s+)?(?:men|man|male)\s*(?:[/&+]|and|or)\s*(?:for\s+)?(?:women|woman|female)\b|\b(?:for\s+)?(?:women|woman|female)\s*(?:[/&+]|and|or)\s*(?:for\s+)?(?:men|man|male)\b|\bfor\s+unisex\b", " unisex ", raw_norm, flags=re.I)
    raw_norm = re.sub(r"\b(?:perfume(?=\s+for)|new\s+no\s+cellophane|no\s+cellophane|brand\s+new|with\s+cap|no\s+cap)\b", " ", raw_norm, flags=re.I)
    if house.lower() in {"dolce & gabbana", "jean paul gaultier", "chanel", "versace", "giorgio armani"}:
        raw_norm = re.sub(r"\b(?:pour homme|for men|for him|mens|men's)\b", " MasculineRelease ", raw_norm, flags=re.I)
    clean = re.sub(r"[()\[\]]", " ", raw_norm)

    labels = {strip_accents(house), *(a for a, canonical in BRAND_ALIASES.items() if canonical.lower() == house.lower())}
    if raw_vendor and raw_vendor.casefold() not in STORE_VENDOR_NAMES:
        labels.add(strip_accents(raw_vendor))
    for alias in sorted(filter(None, labels), key=len, reverse=True):
        clean = re.sub(rf"\b{re.escape(alias)}\b", " ", clean, flags=re.IGNORECASE)

    clean = re.sub(
        r"\b(for\s+women|for\s+woman|for\s+her|for\s+ladies|pour\s+femme|femme|women's|womens|woman's|women|woman|ladies)\b",
        " For Her ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"\beau\s+de\s+parfum\b", " EDP ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\beau\s+de\s+toilette\b", " EDT ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\beau\s+de\s+cologne\b", " EDC ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\b(extrait\s+de\s+parfum|parfum\s+extrait)\b", " Extrait ", clean, flags=re.IGNORECASE)

    clean = re.sub(
        r"\b(\d+(?:\.\d+)?\s*(?:ml|fl\.?\s*oz|oz)|decant|sample|travel\s*spray|vial|tester|no\s*cap|with\s*cap|damaged\s*box|unboxed|new\s*in\s*(?:sealed\s*)?box|nib|sealed|in\s*box|no\s*box|box|flacon|splash|refillable|atomizer|spray|vaporisateur|natural|authentic|100%|for\s+(?:men|man|him)|men's|mens|unisex|pour\s+homme|by|the)\b",
        " ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"['’`/&\-–—|:,.*]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    clean = re.sub(r"\b(For Her)(?:\s+\1)+\b", r"\1", clean, flags=re.IGNORECASE)

    clean = clean.replace("MasculineRelease", "For Him")
    clean = re.sub(r"\b(EDP|EDT|Cologne|Extrait)(?:\s+\1)+\b", r"\1", clean, flags=re.I)
    if house.lower() == "chanel" and re.match(r"bleu de(?:\s|$)", clean, re.I):
        clean = re.sub(r"^bleu de\b", "Bleu de Chanel", clean, flags=re.I)
    if house.lower() == "creed":
        clean = canonical_aventus(clean)
    display_name = clean or raw_title
    slug_key = re.sub(r"[^a-z0-9]+", "-", f"{house.lower()}-{display_name.lower()}").strip("-")
    return display_name, slug_key


# Exact, house-scoped aliases only; never infer concentration for an unknown release.
IDENTITY_ALIASES = {
    "yves saint laurent": {
        "tuxedo sharp patchouli edp": "Tuxedo EDP",
        "le vestiaire tuxedo sharp patchouli edp": "Tuxedo EDP",
        "le vestiaire des parfums tuxedo edp": "Tuxedo EDP",
        "tuxedo le vestiaire des parfums edp": "Tuxedo EDP",
    },
    "xerjoff": {
        "erba pura edp": "Erba Pura",
        "erba pura v edp": "Erba Pura",
        "erba pura edp new w cap": "Erba Pura",
    },
    "giorgio armani": {
        prefix + "stronger with you powerfully " + suffix: "Stronger With You Powerfully EDP"
        for prefix in ("", "emporio ")
        for suffix in ("edp", "edp for him", "for him edp")
    },
    "creed": {"aventus edp men": "Aventus", "aventus official": "Aventus",
              "absolu aventus edp men": "Absolu Aventus", "aventus absolu edp men": "Absolu Aventus",
              "aventus cologne edp men": "Aventus Cologne", "aventus edp w": "Aventus For Her",
              "aventus for her edp women": "Aventus For Her", "iris debonair": "Iris Debonair EDP", "aventus cologne edition":"Aventus Cologne", "aventus cologne edition edp":"Aventus Cologne", "aventus":"Aventus", "aventus edp":"Aventus", "aventus cologne":"Aventus Cologne", "aventus cologne edp":"Aventus Cologne", "aventus for her":"Aventus For Her", "aventus for her edp":"Aventus For Her", "aventus absolu":"Absolu Aventus", "absolu aventus":"Absolu Aventus", "aventus absolu edp":"Absolu Aventus", "absolu aventus edp":"Absolu Aventus"},
    "parfums de marly": {**{n.lower(): n+" EDP" for n in ("Layton", "Althair", "Pegasus", "Greenley", "Godolphin", "Herod", "Sedley", "Percival", "Haltane", "Carlisle", "Oajan")}, "layton edp in":"Layton EDP", "percival edp new in":"Percival EDP"},
    "tom ford": {"oud wood":"Oud Wood EDP", "oud wood edp":"Oud Wood EDP"},
    "dior": {"christian sauvage edt":"Sauvage EDT", "sauvage cologne christian edt":"Sauvage EDT", "sauvage christian edp edition":"Sauvage EDP", "sauvage cologne christian edp":"Sauvage EDP", "sauvage parfum parfum":"Sauvage Parfum", "sauvage parfum edition christian":"Sauvage Parfum", "christian sauvage eau forte":"Sauvage Eau Forte", "sauvage eau forte parfum":"Sauvage Eau Forte"},
}

def concentrations(text):
    text = re.sub(r"\([^)]*\b(?:twist|clone|inspired by)\b[^)]*\)", " ", text, flags=re.I)
    text = re.sub(r"\b(?:parfums? de marly|parfums? prives|roja parfums|bdk parfums|parfums vintage)\b", " ", text, flags=re.I)
    text = re.sub(r"\b(?:pure parfum|pure perfume|parfum pur)\b", "Parfum", text, flags=re.I)
    text = re.sub(r"\b(?:extrait de parfum|parfum extrait)\b", "Extrait", text, flags=re.I)
    text = re.sub(r"\beau de parfum\b", "EDP", text, flags=re.I)
    text = re.sub(r"\beau de toilette\b", "EDT", text, flags=re.I)
    text = re.sub(r"\beau de cologne\b", "EDC", text, flags=re.I)
    return {x.upper() for x in re.findall(r"\b(?:EDP|EDT|EDC|Extrait|Parfum)\b", text, re.I)}


def concentration_evidence(text, house="", vendor=""):
    labels = {house, vendor, *(a for a,c in BRAND_ALIASES.items() if c.casefold() == house.casefold())}
    for label in sorted(filter(None, labels), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(label)}\b", " ", text, flags=re.I)
    return concentrations(text)


def conflicting_concentrations(title, variant, house="", vendor=""):
    tc = concentration_evidence(title, house, vendor)
    vc = concentration_evidence(variant, house, vendor)
    # A single product can have differently labeled variants; conflicting evidence
    # must not be assigned to a known concentration automatically.
    return len(tc) > 1 or len(vc) > 1 or bool(tc and vc and tc != vc)


# Retailer packaging suffixes and descriptor order do not distinguish releases.
PACKAGING_SUFFIX = r"new in(?: sealed box| retail(?: box)?| box)?|new w(?:ith)? cap"
CONCENTRATION_LABEL = r"edp|edt|edc|extrait|parfum"


def normalize_listing_name(name):
    name = re.sub(rf"\s+(?:{PACKAGING_SUFFIX})$", "", name, flags=re.I)
    return re.sub(rf"\s+({CONCENTRATION_LABEL}) (For (?:Her|Him))$", r" \2 \1", name, flags=re.I)


def normalize_listing_id(product_id):
    if alias := CATALOG_ALIASES["listings"].get(product_id):
        return alias[0]
    if product_id.startswith("creed-"):
        alias = IDENTITY_ALIASES["creed"].get(product_id.removeprefix("creed-").replace("-", " "))
        if alias:
            return "creed-" + alias.lower().replace(" ", "-")
    if product_id == "creed-iris-debonair":
        return "creed-iris-debonair-edp"
    suffix = PACKAGING_SUFFIX.replace(" ", "-")
    product_id = re.sub(rf"-(?:{suffix})$", "", product_id)
    return re.sub(rf"-({CONCENTRATION_LABEL})-(for-(?:her|him))$", r"-\2-\1", product_id)


def identity(house, name):
    if house.casefold() == "sensa beauty" and re.fullmatch(r"aventus (?:for her edp|edp for her|cologne edp)", name, re.I):
        house, name = "Creed", canonical_aventus(name)
    # Only collapse repeated descriptors, not distinct gendered releases.
    for gender in ("Her", "Him"):
        pattern = rf"\bFor {gender}\b"
        matches = list(re.finditer(pattern, name, re.I))
        for m in reversed(matches[1:]): name = name[:m.start()] + name[m.end():]
    name = re.sub(r"\s+", " ", name).strip()
    if house.casefold() == "creed" and re.fullmatch(r"aventus (?:for her(?: edp)?|edp for her)", name, re.I): name = "Aventus For Her"
    if house.casefold() == "dior":
        name = re.sub(r"\bChristian\b", " ", name, flags=re.I)
        name = re.sub(r"\s+", " ", name).strip()
        if re.fullmatch(r"Sauvage Elixir(?: EDP)?", name, re.I): name = "Sauvage Elixir"
        if re.fullmatch(r"Sauvage Eau Forte(?: Parfum)?", name, re.I): name = "Sauvage Eau Forte"
    # Keep explicit contradictory concentration tokens separate pending review.

    house = house_alias(house) or BRAND_ALIASES.get(strip_accents(house).lower().strip(), house)
    key = re.sub(r"[^a-z0-9]+", " ", strip_accents(name).lower()).strip()
    aliases = IDENTITY_ALIASES.get(house.lower(), {})
    name = aliases.get(key, name)
    name = normalize_listing_name(name)
    key = re.sub(r"[^a-z0-9]+", " ", strip_accents(name).lower()).strip()
    name = aliases.get(key, name)
    fid = re.sub(r"[^a-z0-9]+", "-", strip_accents(house + " " + name).lower()).strip("-")
    if alias := CATALOG_ALIASES["listings"].get(fid):
        fid, name = alias
    return house, name, fid

def valid_gtin(value):
    s = str(value or '').strip()
    if not s.isdigit() or len(s) not in (8, 12, 13, 14) or len(set(s)) == 1: return None
    if (sum(int(c)*(3 if i%2==0 else 1) for i,c in enumerate(reversed(s[:-1]))) + int(s[-1])) % 10: return None
    return s.zfill(14)


def extract_gtin(record):
    # Never treat arbitrary SKU or product-level barcode as a variant barcode.
    if not isinstance(record, dict): return None
    values = {valid_gtin(v) for k,v in record.items() if re.sub(r"[^a-z0-9]", "", str(k).lower()) in {"barcode","gtin","gtin8","gtin12","gtin13","gtin14","upc","ean" }}
    values.discard(None)
    return next(iter(values)) if len(values) == 1 else None


def variant_gtin(product, variant):
    value = extract_gtin(variant)
    explicit = any(re.sub(r"[^a-z0-9]", "", str(k).lower()) in {"barcode","gtin","gtin8","gtin12","gtin13","gtin14","upc","ean"} and v for k,v in variant.items())
    if explicit or len(product.get("variants") or []) != 1:
        return value
    return extract_gtin(product)


def remember_identity(entry):
    offer = entry['offer']
    key = offer.get('sourceKey')
    if not key: return
    signature = [entry['house'].casefold(), entry['size_ml'], entry['is_tester'], entry['slug'], sorted(entry.get('concentrationEvidence') or concentrations(entry['name']))]
    old = IDENTITIES.get(key)
    # Only reuse a stable mapping when the normalized identity still agrees.
    if old and old.get('signature') == signature and old.get('id') == entry['slug']:
        offer['identityConfidence'] = 'persistent-exact'
    else: offer['identityConfidence'] = 'normalized-exact'
    IDENTITIES[key] = {'signature': signature, 'id': entry['slug'], 'name': entry['name'], 'gtin': offer.get('gtin'), 'lastSeenAt': NOW, 'rawTitle': offer.get('rawTitle'), 'rawVariant': offer.get('rawVariant')}


def match_gtins(entries):
    groups = {}
    for e in entries:
        g = e['offer'].get('gtin')
        if g: groups.setdefault(g, []).append(e)
    for g, group in groups.items():
        # GTIN corroborates spelling only: never override concentration, edition or condition.
        signatures = {(e['house'].casefold(), e['size_ml'], e['is_tester'], e['slug']) for e in group}
        if len(signatures) != 1:
            cores = []
            for e in group:
                name = re.sub(r'[^a-z0-9]+',' ',strip_accents(e['name']).lower()).strip()
                m = re.search(r' (edp|edt|extrait|parfum)$',name)
                cores.append((name[:m.start()] if m else name, m.group(1) if m else ''))
            explicit = {c for _,c in cores if c}
            if len({x[:3] for x in signatures}) == 1 and len({n for n,c in cores}) == 1 and len(explicit) == 1 and any(not c for n,c in cores) and len({e['offer']['store'] for e in group}) > 1:
                target = next(e for e,(_,c) in zip(group,cores) if c)
                for e in group:
                    e['slug'],e['name'] = target['slug'],target['name']
                    remember_identity(e)
            else:
                print('[GTIN conflict]', g, sorted(signatures)); continue
        if len({e['offer']['store'] for e in group}) > 1:
            for e in group: e['offer']['identityConfidence'] = 'gtin-corroborated'


def is_blocked_offer(offer):
    if offer.get("sourceKey") in BLOCKED_SOURCE_KEYS: return True
    if offer.get("store") == "PerfumeOnline":
        url = offer.get("productUrl") or offer.get("url") or ""
        variant = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("variant", [""])[0]
        if f"PerfumeOnline:{variant}" in BLOCKED_SOURCE_KEYS: return True
    return unsupported_format(" ".join(str(offer.get(k) or "") for k in ("rawTitle", "rawVariant", "productType")))


def quarantine_contaminated_history(history):
    # Keep the historical data for review, but never reuse its mixed-format statistics.
    for key in CONTAMINATED_HISTORY_KEYS:
        archive = "quarantine:deodorant-v52:" + key
        if key in history and archive not in history:
            history[archive] = history.pop(key)
            print("[History quarantine]", key)


def can_restore_offer(offer, previous, *, jomashop_unavailable=False):
    if offer.get("sourceKey") in OBSERVED_SOURCE_KEYS or is_blocked_offer(offer): return False
    timestamp = offer.get("lastSeenAt") or previous.get("updatedAt")
    try:
        age = datetime.fromisoformat(NOW.replace("Z", "+00:00")) - datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        # Keep the last verified Jomashop snapshot visible during a storefront outage.
        # Observed out-of-stock products are still excluded above.
        if jomashop_unavailable and offer.get("store") == "Jomashop":
            return age.total_seconds() >= 0
        return 0 <= age.total_seconds() <= STALE_MAX_HOURS * 3600
    except (ValueError, TypeError, AttributeError):
        return False


def restore_stale(previous, bottles, decants, *, jomashop_unavailable=False):
    fresh_keys = {e['offer'].get('sourceKey') for e in bottles if e['offer'].get('sourceKey')}
    counts = Counter((e['offer']['store'],e['slug'],e['size_ml'],e['is_tester']) for e in bottles)
    old_counts = Counter(o['store'] for f in previous.get('fragrances',[]) for s in f['sizes'] for o in s['offers']  )
    new_counts = Counter(k[0] for k in counts)
    for st,n in old_counts.items():
        if n >= 10 and new_counts[st] < .8*n: DEGRADED.add(st)
    for f in previous.get('fragrances',[]):
        house,name,fid = identity(f['house'],f['name'])
        if excluded_condition(name): continue
        for s in f['sizes']:
            for o in s['offers']:
                k=(o['store'],fid,s['ml'],s['isTester'])
                if o['store'] not in DEGRADED or k in counts or o.get('sourceKey') in fresh_keys or not can_restore_offer(o, previous, jomashop_unavailable=jomashop_unavailable): continue
                offer={**o,'stale':True,'lastSeenAt':o.get('lastSeenAt') or previous.get('updatedAt')}
                bottles.append(dict(slug=fid,house=house,name=name,tier=f['tier'],notes=f.get('notes',[]),images=f.get('images',[]),size_ml=s['ml'],is_tester=s['isTester'],retail=s.get('retail',0),offer=offer)); counts[k]+=1
    fresh_decant_keys = {d['option'].get('sourceKey') for d in decants if d['option'].get('sourceKey')}
    seen={(d['slug'],d['option']['store'],d['option']['ml']) for d in decants}
    for d in previous.get('decants',[]):
        house, name, fid = identity(d['house'], d['name'])
        slug = "decant-" + fid
        for o in d['options']:
            k=(slug,o['store'],o['ml'])
            if o['store'] in DEGRADED and k not in seen and o.get('sourceKey') not in fresh_decant_keys and not excluded_condition(d['name']) and can_restore_offer(o, previous, jomashop_unavailable=jomashop_unavailable):
                decants.append(dict(slug=slug,house=house,name=name,notes=d.get('notes',[]),images=d.get('images',[]),option={**o,'stale':True,'lastSeenAt':o.get('lastSeenAt') or previous.get('updatedAt')})); seen.add(k)
    print('[Degraded retailers]', sorted(DEGRADED))


def normalize_title(raw_title, house="", raw_vendor="", variant=""):
    # Remove explicit marketing annotations, not arbitrary parenthetical editions.
    raw_title = re.sub(r"\([^)]*\b(?:twist|clone|inspired by)\b[^)]*\)", " ", raw_title, flags=re.I)
    name, _ = _legacy_normalize_title(raw_title, house, raw_vendor)
    tc, vc = concentration_evidence(raw_title, house, raw_vendor), concentration_evidence(variant, house, raw_vendor)
    if vc and not tc and len(vc) == 1:
        c = next(iter(vc))
        if c not in concentrations(name): name += " " + {"EXTRAIT":"Extrait", "PARFUM":"Parfum", "EDC":"EDC"}.get(c,c)
    _, name, fid = identity(house, name)
    return name, fid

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


def _merge_two_size_maps(dst_sizes: dict, src_sizes: dict):
    for s_key, s_bucket in src_sizes.items():
        if s_key not in dst_sizes:
            dst_sizes[s_key] = {
                "ml": s_bucket["ml"],
                "label": s_bucket["label"],
                "isTester": s_bucket["isTester"],
                "retail": s_bucket["retail"],
                "offers_by_store": dict(s_bucket["offers_by_store"]),
            }
        else:
            dst_b = dst_sizes[s_key]
            dst_b["retail"] = max(dst_b["retail"], s_bucket["retail"])
            for store, offer in s_bucket["offers_by_store"].items():
                if store not in dst_b["offers_by_store"] or (bool(offer.get("stale")), offer["price"]) < (bool(dst_b["offers_by_store"][store].get("stale")), dst_b["offers_by_store"][store]["price"]):
                    dst_b["offers_by_store"][store] = offer


def canonical_aventus(name):
    t = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    t = re.sub(r"\b(?:edp|eau de parfum|perfume|new)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return {"aventus": "Aventus", "aventus cologne": "Aventus Cologne",
            "absolu aventus": "Absolu Aventus", "aventus absolu": "Absolu Aventus",
            "aventus for her": "Aventus For Her"}.get(t, name)


def merge_catalog_for_comparison(grouped_bottles):
    merged = {}
    for item in grouped_bottles.values():
        house, name, fid = identity(item["house"], item["name"])
        dst = merged.setdefault(fid, {**item, "id": fid, "house": house, "name": name, "images": [], "sizes_map": {}})
        add_unique_images(dst["images"], item.get("images", []))
        _merge_two_size_maps(dst["sizes_map"], item["sizes_map"])
    return merged


def classify_tier(house: str) -> str:
    h = house.lower().strip()
    if h in NICHE_BRANDS:
        return "Niche"
    if h in HIGH_END_BRANDS:
        return "High-End Designer"
    return "Designer"


def normalize_cj_store_name(adv_name: str, link: str, adv_id: str = "") -> str:
    text = f"{adv_name} {link}".lower()
    if "jomashop" in text or adv_id == "2746548":
        return "Jomashop"
    if "fragranceshop" in text or "fragrance shop" in text or adv_id == "7287203":
        return "FragranceShop"
    return adv_name.strip() or "CJ Partner"


def fetch_cj_products():
    token = os.environ.get("CJ_PERSONAL_TOKEN", "").strip()
    company_id = os.environ.get("CJ_COMPANY_ID", "").strip()
    website_id = os.environ.get("CJ_WEBSITE_ID", "").strip()
    advertiser_raw = os.environ.get("CJ_ADVERTISER_IDS", "").strip()

    if not token or not company_id or not website_id:
        print("[CJ API] Missing credentials; skipping CJ sync.")
        return [], []

    advertiser_ids = [a.strip() for a in advertiser_raw.split(",") if a.strip().isdigit()]
    targets = [a for a in (advertiser_ids or ["2746548", "7287203"]) if a in {"2746548", "7287203"}]

    bottles = []
    decants = []
    keywords_list = [
        "",
        "eau de parfum", "eau de toilette", "extrait de parfum",
        "cologne spray", "perfume spray", "fragrance",
        "creed fragrance", "aventus", "parfums de marly", "xerjoff", "tom ford fragrance", "creed aventus", "absolu aventus", "aventus cologne", "aventus for her",
        "nishane", "initio", "amouage", "dior", "versace", "armani", "ysl"
    ]

    for adv_id in targets:
        adv_bottles = 0
        adv_decants = 0
        partner_filter = f'partnerIds: ["{adv_id}"],' if adv_id else ""

        rejected = Counter()
        returned_advertisers = Counter()
        examples = Counter()
        seen_cj = set()
        for kw in keywords_list:
            keyword_filter = f'keywords: "{kw}",' if kw else ""
            query = f"""
            {{
              products(
                companyId: "{company_id}",
                {partner_filter}
                {keyword_filter}
                limit: 100
              ) {{
                resultList {{
                  title
                  brand
                  imageLink
                  advertiserId
                  advertiserName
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
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
                print(f"[CJ API][{adv_id or 'ALL'}] Query '{kw}' HTTP {exc.code}: {err_body}")
                if exc.code in (400, 401, 403):
                    break
                continue
            except Exception as exc:
                print(f"[CJ API][{adv_id or 'ALL'}] Query '{kw}' failed: {exc}")
                continue

            if data.get("errors"):
                print(f"[CJ API][{adv_id or 'ALL'}] GraphQL error on '{kw}': {data['errors']}")
                continue

            products_node = (data.get("data") or {}).get("products") or {}
            results = products_node.get("resultList") or []

            print(f"[CJ API][{adv_id}] query={kw or 'advertiser-only'} raw={len(results)}")
            if len(results) == 100: print(f"[CJ API][{adv_id}] result limit reached; completeness unknown")
            if adv_id == "2746548" and kw: print("[CJ query examples]", kw, [str(x.get("title", ""))[:160] for x in results[:3]])
            for item in results:
                title = (item.get("title") or "").strip()
                raw_brand = (item.get("brand") or "").strip()
                house = resolve_house(raw_brand, title)
                adv_id_item = str(item.get("advertiserId") or "").strip()
                link = (((item.get("linkCode") or {}).get("clickUrl")) or "").strip()
                adv_name = (item.get("advertiserName") or "").strip()
                img_link = (item.get("imageLink") or "").strip()
                images = [img_link] if img_link.startswith("http") else []

                returned_advertisers[(adv_id_item, adv_name)] += 1
                reason = None
                if not adv_id_item: reason = "missing_advertiser"
                elif adv_id_item != adv_id: reason = "advertiser_mismatch"
                elif not title: reason = "missing_title"
                elif not is_strict_cj_fragrance(title): reason = "title_filter"
                if reason:
                    rejected[reason] += 1
                    if examples[reason] < 5 or "aventus" in title.lower():
                        print(f"[CJ API][{adv_id}] reject={reason} returned={adv_id_item} name={adv_name!r} title={title!r}")
                        examples[reason] += 1
                    continue
                store_name = {"2746548":"Jomashop", "7287203":"FragranceShop"}.get(adv_id_item, "")
                if urllib.parse.urlsplit(link).scheme != "https":
                    rejected["missing_product_link"] += 1
                    continue

                fingerprint = (adv_id_item, title, link, str(item.get("price")), str(item.get("salePrice")))
                if fingerprint in seen_cj:
                    rejected["duplicate"] += 1
                    continue
                seen_cj.add(fingerprint)

                try:
                    reg_price = float(((item.get("price") or {}).get("amount")) or 0)
                    sale_price = float(((item.get("salePrice") or {}).get("amount")) or 0)
                except (ValueError, TypeError):
                    rejected["invalid_price"] += 1
                    continue

                price = sale_price if sale_price > 0 and (reg_price <= 0 or sale_price < reg_price) else reg_price
                if not math.isfinite(price) or price <= 0 or price > 3000:
                    rejected["price_range"] += 1
                    if "aventus" in title.lower(): print(f"[CJ Aventus] reject price {title!r}")
                    continue

                size_ml = resolve_variant_size_ml(title, "", price)
                if size_ml <= 0:
                    rejected["unknown_size"] += 1
                    if "aventus" in title.lower(): print(f"[CJ Aventus] reject size {title!r}")
                    continue

                if excluded_condition(title) or unsupported_format(title):
                    rejected["excluded_condition"] += 1
                    continue
                tier = classify_tier(house)
                is_tester = "tester" in title.lower()
                clean_name, slug = normalize_title(title, house, raw_brand)

                if 1 <= size_ml <= MAX_DECANT_ML and 4 <= price <= 85:
                    decants.append({
                        "slug": f"decant-{slug}",
                        "house": house,
                        "name": clean_name,
                        "notes": [],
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
                    retail = round(reg_price) if reg_price > price else 0
                    bottles.append({
                        "slug": slug,
                        "name": clean_name,
                        "house": house,
                        "tier": tier,
                        "notes": [],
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
                    if "aventus" in title.lower(): print(f"[CJ Aventus] accepted {title!r} -> {clean_name!r} {size_ml}ml")
                else:
                    rejected["condition_or_size"] += 1
                    if "aventus" in title.lower(): print(f"[CJ Aventus] reject condition_or_size {title!r}")
            time.sleep(0.25)

        print(f"[CJ API][{adv_id}] returned advertisers={dict(returned_advertisers)}")
        print(f"[CJ API][{adv_id}] unique={len(seen_cj)} rejected={dict(rejected)}")
        print(f"[CJ API][Advertiser {adv_id or 'ALL'}] Collected {adv_bottles} fragrances & {adv_decants} samples")

    print(f"[CJ API Total] Collected {len(bottles)} full bottles and {len(decants)} samples")
    return bottles, decants


def _ingest_shopify_product(prod: dict, cfg: dict, fx_multiplier: float, bottles: list, decants: list, rejected=None):
    if rejected is None: rejected = Counter()
    for variant in prod.get("variants") or []:
        if variant.get("id"): OBSERVED_SOURCE_KEYS.add(f"{cfg['name']}:{variant['id']}")
    title = (prod.get("title") or "").strip()
    if not title or NON_FRAGRANCE_RE.search(title):
        rejected["title"] += 1
        return

    if cfg.get("require_perfume_type"):
        product_type = (prod.get("product_type") or "").strip().casefold()
        if product_type != "perfume" and (product_type or not concentrations(title)):
            rejected["product_type"] += 1
            return

    if PREORDER_RE.search(title) or INVALID_CONDITION_RE.search(title):
        rejected["excluded_condition"] += 1
        return
    raw_vendor = (prod.get("vendor") or "").strip()
    house = resolve_house(raw_vendor, title)
    handle = (prod.get("handle") or "").strip()
    tags_raw = prod.get("tags", [])
    if isinstance(tags_raw, str):
        tags_raw = [x.strip() for x in tags_raw.split(",")]
    notes = []
    prod_images = extract_shopify_images(prod, limit=4)
    product_url = build_store_url(cfg, handle)
    tier = classify_tier(house)

    seen_variants = set()
    for var in (prod.get("variants") or []):
        vid = var.get("id")
        if vid is not None and vid in seen_variants: continue
        if vid is not None: seen_variants.add(vid)
        if "aventus" in title.lower(): print(f"[Aventus variant] {cfg['name']} {title!r} variant={var.get('title')!r} available={var.get('available')} price={var.get('price')}")
        if var.get("available") is not True:
            rejected["unavailable"] += 1
            continue
        try:
            raw_price = float(var.get("price", 0))
            raw_compare_at = float(var.get("compare_at_price") or 0)
        except (ValueError, TypeError):
            rejected["invalid_price"] += 1
            continue

        price = round(raw_price * fx_multiplier, 2)
        compare_at = round(raw_compare_at * fx_multiplier, 2)
        if not math.isfinite(price) or price <= 0:
            rejected["invalid_price"] += 1
            continue
        if not math.isfinite(compare_at): compare_at = 0

        var_title = (var.get("title") or "").strip()
        format_text = " ".join(str(v or "") for v in (title, var_title, prod.get("product_type"), var.get("option1"), var.get("option2"), var.get("option3")))
        if f"{cfg['name']}:{vid}" in BLOCKED_SOURCE_KEYS or unsupported_format(format_text):
            rejected["unsupported_format"] += 1
            continue
        if excluded_condition(title, var_title):
            rejected["excluded_condition"] += 1
            continue
        direct_url = f"https://{cfg['domain']}/products/{handle}" + (f"?variant={vid}" if vid else "")
        product_url = build_store_url(cfg, handle + (f"?variant={vid}" if vid else ""))
        combined_text = f"{title} {var_title}".lower()
        if unsupported_format(combined_text) or NON_FRAGRANCE_RE.search(var_title):
            rejected["unsupported_format"] += 1
            continue
        size_ml = resolve_variant_size_ml(title, var_title, price)
        if size_ml <= 0:
            rejected["unknown_size"] += 1
            continue

        is_tester = "tester" in combined_text
        if conflicting_concentrations(title, var_title, house, raw_vendor):
            rejected["concentration_conflict"] += 1
            continue
        clean_name, slug = normalize_title(title, house, raw_vendor, var_title)
        if "aventus" in title.lower(): print(f"[Aventus identity] {cfg['name']} {house} {slug} size={size_ml} tester={is_tester}")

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
                    "productUrl": direct_url,
                    "sourceKey": f"{cfg['name']}:{vid}" if vid else None,
                    "gtin": variant_gtin(prod, var),
                    "rawTitle": title,
                    "rawVariant": var_title,
                    "productType": prod.get("product_type"),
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
                "retail": round(compare_at) if compare_at > price else 0,
                "offer": {
                    "store": cfg["name"],
                    "price": price,
                    "isAffiliate": cfg["is_affiliate"],
                    "badge": cfg["badge"],
                    "url": product_url,
                    "productUrl": direct_url,
                    "sourceKey": f"{cfg['name']}:{vid}" if vid else None,
                    "gtin": variant_gtin(prod, var),
                    "rawTitle": title,
                    "rawVariant": var_title,
                    "productType": prod.get("product_type"),
                }
            })
        else:
            rejected["condition_or_size"] += 1


def fetch_shopify_store(store_key, cfg, cad_to_usd=0.701):
    bottles, decants = [], []
    fx = cad_to_usd if cfg.get("currency") == "CAD" else 1.0
    base = "https://" + cfg["domain"]
    seen, handles, rejected = set(), set(), Counter()
    blocked = False
    def get(url):
        nonlocal blocked
        if blocked: return None
        try:
            if cfg["name"] == "Maple Prime": time.sleep(float(os.getenv("MAPLE_REQUEST_DELAY", "1.2")))
            return _read_url_bytes(url, timeout=20, headers=BOT_HEADERS)
        except urllib.error.HTTPError as e:
            rejected[f"http_{e.code}"] += 1
            if e.code in (403, 429):
                blocked = True
                DEGRADED.add(cfg["name"])
                if e.code == 429: print(f"[{cfg['name']}] Retry-After={e.headers.get('Retry-After', 'unspecified') if e.headers else 'unspecified'}; deferred to next sync")
                print(f"[{cfg['name']}] access stopped: HTTP {e.code}")
        except Exception as e:
            rejected[type(e).__name__] += 1
        return None
    def payload(url):
        raw = get(url)
        if raw is None: return {}
        try: return json.loads(raw)
        except ValueError: rejected["invalid_json"] += 1; return {}
    def ingest(p):
        h = str(p.get("handle") or "").lower()
        key = str(p.get("id") or h)
        if not key or key in seen or (h and h in handles): return False
        seen.add(key)
        if h: handles.add(h)
        before = len(bottles)+len(decants)
        bb, dd = len(bottles), len(decants)
        _ingest_shopify_product(p,cfg,fx,bottles,decants,rejected)
        if "aventus" in str(p.get("title", "")).lower():
            print(f"[{cfg['name']}] Aventus product {p.get('title')!r}: accepted bottles={len(bottles)-bb} samples={len(decants)-dd}")
        return True
    # Try ID-based pagination as well as page-based endpoints; stop on no progress.
    for path, mode in [("/products.json", "page"), ("/collections/all/products.json", "page"), ("/products.json", "since_id")]:
        cursor = 0
        signatures = set()
        for page in range(1,201):
            if blocked: break
            param = f"page={page}" if mode == "page" else f"since_id={cursor}"
            products = payload(f"{base}{path}?limit=250&{param}").get("products") or []
            if not products: break
            signature = tuple(sorted(str(p.get("id") or p.get("handle")) for p in products))
            if signature in signatures: break
            signatures.add(signature)
            added = sum(ingest(p) for p in products)
            ids = [int(p['id']) for p in products if str(p.get('id','')).isdigit()]
            next_cursor = max(ids, default=cursor)
            if mode == "since_id":
                if next_cursor <= cursor: break
                cursor = next_cursor
            elif not added and page > 2: break
            if len(products)<250: break
            time.sleep(.2)
    print(f"[{cfg['name']}] list unique={len(seen)}")
    # Sitemap and targeted discovery supplement even nonempty lists.
    candidates = set()
    def add_url(url):
        u = urllib.parse.urlsplit(urllib.parse.urljoin(base,url))
        if (u.hostname or '').removeprefix('www.') != cfg['domain'].removeprefix('www.'): return
        m = re.fullmatch(r'/products/([a-zA-Z0-9_-]+)/?',u.path)
        if m: candidates.add(m.group(1).lower())
    if not blocked:
        robots = RobotFileParser(); raw = get(base+'/robots.txt')
        robots.parse(raw.decode('utf-8','replace').splitlines() if raw else [])
        def allowed(url): return robots.can_fetch('InTheNoseCatalogSync',url)
        maps = deque([base+'/sitemap.xml']); visited = set()
        while maps and len(visited)<100 and not blocked:
            url=maps.popleft()
            if url in visited or not allowed(url): continue
            if (urllib.parse.urlsplit(url).hostname or '').removeprefix('www.') != cfg['domain'].removeprefix('www.'): continue
            visited.add(url); raw=get(url)
            if not raw: continue
            try: root=ET.fromstring(raw)
            except ET.ParseError: rejected['invalid_sitemap']+=1; continue
            for el in root:
                loc=next((c.text for c in el if c.tag.split('}')[-1]=='loc'),None)
                if not loc: continue
                if el.tag.split('}')[-1]=='sitemap' and 'product' in loc.lower(): maps.append(loc)
                elif el.tag.split('}')[-1]=='url': add_url(loc)
        for term in ('aventus','absolu aventus','aventus cologne','aventus for her','creed','parfums de marly','xerjoff','tom ford','dior','chanel','amouage','nishane','initio','ysl'):
            if blocked: break
            url=base+'/search/suggest.json?'+urllib.parse.urlencode({'q':term,'resources[type]':'product','resources[limit]':10})
            if not allowed(url): continue
            results=payload(url).get('resources',{}).get('results',{}).get('products',[])
            for p in results: add_url(str(p.get('url') or ''))
            time.sleep(.2)
        pending=sorted(candidates-handles,key=lambda h:(0 if 'aventus' in h else 1 if 'creed' in h else 2,h))
        limit=max(0,int(os.getenv('SHOPIFY_DETAIL_LIMIT','500')))
        print(f"[{cfg['name']}] discovered handles={len(candidates)} unseen={len(pending)} detail budget={limit}")
        for h in pending[:limit]:
            if blocked: break
            url=base+'/products/'+h+'.json'
            if not allowed(url): rejected['robots_denied']+=1; continue
            p=payload(url).get('product')
            if p: ingest(p)
            else: rejected['missing_product_detail']+=1
            time.sleep(.25)
    print(f"[{cfg['name']}] unique products={len(seen)} rejected={dict(rejected)}")
    print(f"[{cfg['name']}] Collected {len(bottles)} full bottles & {len(decants)} samples")
    return bottles, decants


def fetch_feed_only_stores():
    bottles = []
    decants = []

    for scfg in FEED_ONLY_STORES:
        feed_url = os.environ.get(scfg["feed_env"], "").strip()
        if not feed_url.startswith("https://"):
            print(f"[{scfg['name']}] Authorized feed not configured ({scfg['feed_env']})")
            continue
        try:
            raw_bytes = _read_url_bytes(feed_url, timeout=30)
            if raw_bytes.startswith(b"\x1f\x8b"): raw_bytes = gzip.decompress(raw_bytes)
            raw = raw_bytes.decode("utf-8-sig", errors="replace")
        except Exception as exc:
            print(f"[{scfg['name']}] Affiliate feed fetch failed: {type(exc).__name__}")
            DEGRADED.add(scfg["name"])
            continue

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
                print(f"[{scfg['name']}] XML feed parse error: {exc}")
        else:
            reader = csv.DictReader(io.StringIO(raw))
            for r in reader:
                rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in r.items()})

        store_b = 0
        store_d = 0
        for r in rows:
            title = r.get("title") or r.get("name") or r.get("product_name") or ""
            raw_brand = r.get("brand") or r.get("manufacturer") or r.get("vendor") or ""
            link = r.get("link") or r.get("url") or r.get("buy_url") or ""
            if urllib.parse.urlsplit(link).scheme != "https": continue
            img = r.get("image_link") or r.get("image") or r.get("image_url") or ""
            avail = (r.get("availability") or "").lower()
            if avail.strip() not in {"in stock", "in_stock", "instock", "available"} or not title or excluded_condition(title) or unsupported_format(title):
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
                    "notes": [],
                    "images": images,
                    "option": {
                        "ml": size_ml,
                        "label": f"{size_ml}ml Sample",
                        "price": round(price, 2),
                        "store": scfg["name"],
                        "isAffiliate": True,
                        "url": link,
                        "gtin": extract_gtin(r),
                    }
                })
                store_d += 1
            elif is_valid_full_bottle(title, "", size_ml, price, tier):
                bottles.append({
                    "slug": slug,
                    "name": clean_name,
                    "house": house,
                    "tier": tier,
                    "notes": [],
                    "images": images,
                    "size_ml": size_ml,
                    "is_tester": is_tester,
                    "retail": round(reg_price) if reg_price > price else 0,
                    "offer": {
                        "store": scfg["name"],
                        "price": round(price, 2),
                        "isAffiliate": True,
                        "badge": "Partner",
                        "url": link,
                        "gtin": extract_gtin(r),
                    }
                })
                store_b += 1

        print(f"[{scfg['name']}] Feed collected {store_b} full bottles & {store_d} samples")

    return bottles, decants


class StoreHTML(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.links, self.scripts, self.meta = [], [], {}
        self.product_links, self.next_page, self.configs = [], None, []
        self.size_choices = []
        self.active = False
        self.feed(source)
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "span" and "size-btn" in a.get("class", "").split() and a.get("data-product-id"):
            self.size_choices.append(a)
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
            if "product-item-link" in a.get("class", "").split():
                self.product_links.append(a["href"])
            if a.get("aria-label") == "Next" and "next" in a.get("class", "").split():
                self.next_page = a["href"]
        if tag == "meta" and a.get("content"):
            self.meta[a.get("property") or a.get("name") or ""] = a["content"]
        if tag == "script":
            self.active = {"application/ld+json": self.scripts, "application/json": self.configs}.get(a.get("type", "").lower())
            if self.active is not None:
                self.active.append("")
    def handle_data(self, data):
        if self.active:
            self.active[-1] += data
    def handle_endtag(self, tag):
        if tag == "script": self.active = False


def _extract_public_products(html_text, page=None):
    if page is None:
        page = StoreHTML(html_text)
    found = []
    def walk(node):
        if isinstance(node, list):
            for n in node: walk(n)
        elif isinstance(node, dict):
            types = node.get("@type", [])
            if isinstance(types, str): types = [types]
            if any(str(t).split("/")[-1] == "Product" for t in types):
                found.append(node)
            for key in ("@graph", "hasVariant", "mainEntity", "itemListElement", "item"):
                if key in node: walk(node[key])
    for script in page.scripts:
        try: walk(json.loads(script))
        except (ValueError, TypeError): continue
    if not found and page.meta.get("og:type") == "product":
        m = page.meta
        found.append({"name": m.get("og:title"), "image": m.get("og:image"), "offers": {"price": m.get("product:price:amount"), "priceCurrency": m.get("product:price:currency"), "availability": m.get("product:availability")}})
    return found


def ingest_public_shopify_product(html, url, cfg, bottles, decants):
    meta = re.search(r"\bvar meta\s*=\s*", html)
    if not meta:
        return
    try:
        product = json.JSONDecoder().raw_decode(html[meta.end():])[0].get("product") or {}
    except (ValueError, AttributeError):
        return
    page_path = urllib.parse.urlsplit(url).path.rstrip("/")
    if not product.get("handle") or page_path != "/products/" + product["handle"]:
        return
    variants = {str(variant["id"]): variant for variant in product.get("variants", []) if variant.get("id")}
    for schema in _extract_public_products(html):
        if not schema.get("name") or not isinstance(schema.get("offers"), (list, dict)):
            continue
        offers = schema["offers"] if isinstance(schema["offers"], list) else [schema["offers"]]
        validated = []
        for offer in offers:
            if not isinstance(offer, dict) or offer.get("priceCurrency") != "USD":
                continue
            target = urllib.parse.urlsplit(urllib.parse.urljoin(url, offer.get("url") or ""))
            variant_id = urllib.parse.parse_qs(target.query).get("variant", [""])[0]
            variant = variants.get(variant_id)
            if not variant or target.hostname != cfg["domain"] or target.path.rstrip("/") != page_path:
                continue
            label = variant.get("public_title") or ""
            if not isinstance(label, str) or not parse_single_size_ml(label):
                continue
            availability = str(offer.get("availability", "")).rsplit("/", 1)[-1]
            if availability not in ("InStock", "OutOfStock"):
                continue
            try:
                price = float(offer["price"])
                listed_price = float(variant["price"]) / 100
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(price) or price <= 0 or abs(price - listed_price) > 0.005:
                continue
            validated.append({"id": variant_id, "title": label, "price": price,
                              "available": availability == "InStock", "barcode": extract_gtin(offer)})
        if validated:
            images = schema.get("image") or []
            shopify_cfg = {**AFFILIATE_CONFIG["venba"], **cfg}
            _ingest_shopify_product({
                "title": schema["name"], "vendor": product.get("vendor") or "",
                "product_type": product.get("type") or "", "handle": product["handle"],
                "images": [images] if isinstance(images, str) else images,
                "variants": validated,
            }, shopify_cfg, 1.0, bottles, decants)
            return


def ingest_beautyliv_product(html, url, cfg, bottles, decants):
    page = StoreHTML(html)
    if page.meta.get("og:type") != "product" or page.meta.get("product:price:currency") != "USD":
        return
    active_ids = {size["data-product-id"] for size in page.size_choices if "active" in size.get("class", "").split()}
    info = None
    for block in page.configs:
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if isinstance(data, list):
            info = next((item for item in data if isinstance(item, dict)
                         and str(item.get("item_id")) in active_ids and item.get("item_category") == "FRAGRANCE"), None)
            if info:
                break
    if not info or not info.get("item_name") or not info.get("item_brand"):
        return
    variants, destinations = [], {}
    for size in page.size_choices:
        handle = size.get("data-product-link") or ""
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", handle):
            continue
        try:
            available = int(size.get("data-stock", "0")) > 0
        except ValueError:
            continue
        variant_id = size["data-product-id"]
        destinations[variant_id] = cfg["default_url"] + "/product/" + handle
        variants.append({
            "id": variant_id, "title": size.get("data-size", ""), "available": available,
            "price": size.get("data-price"), "compare_at_price": size.get("data-oldprice"),
        })
    photo = page.meta.get("og:image")
    title = info["item_name"]
    if url.endswith("/creed-aventus-eau-de-parfum-women") and info["item_brand"].casefold() == "creed":
        title = "Aventus For Her Eau de Parfum"
    product = {"title": title, "vendor": info["item_brand"],
               "handle": url.rsplit("/", 1)[-1], "images": [photo] if photo else [], "variants": variants}
    new_bottles, new_decants = [], []
    _ingest_shopify_product(product, {**cfg, "is_affiliate": False, "badge": "Store"}, 1, new_bottles, new_decants)
    for offer in [b["offer"] for b in new_bottles] + [d["option"] for d in new_decants]:
        target = destinations[offer["sourceKey"].split(":", 1)[1]]
        offer.update(url=target, productUrl=target)
    bottles.extend(new_bottles)
    decants.extend(new_decants)


def scrape_public_store(cfg):
    bottles, decants = [], []
    base = cfg["default_url"]
    host = urllib.parse.urlsplit(base).hostname.removeprefix("www.")
    def local(url):
        u = urllib.parse.urlsplit(url)
        return u.scheme == "https" and (u.hostname or "").removeprefix("www.") == host
    def read(url):
        return _read_url_bytes(url, timeout=12, headers=BROWSER_FALLBACK_HEADERS).decode("utf-8", errors="replace")
    robots = RobotFileParser()
    try:
        rules = read(base.rstrip("/") + "/robots.txt")
        robots.parse(rules.splitlines())
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            DEGRADED.add(cfg["name"])
            print(f"[{cfg['name']}] robots unavailable: {exc}"); return bottles, decants
        robots.parse([]); rules = ""
    except Exception as exc:
        print(f"[{cfg['name']}] robots unavailable: {exc}"); return bottles, decants
    def allowed(u): return local(u) and robots.can_fetch("InTheNoseCatalogSync", u)
    maps = deque(cfg.get("sitemaps", []))
    if not cfg.get("product_sitemaps_only"):
        maps.extend(line.split(":", 1)[1].strip() for line in rules.splitlines() if line.lower().startswith("sitemap:"))
    seen_maps, urls = set(), dict()
    while maps and len(seen_maps) < 100:
        u = maps.popleft()
        if u in seen_maps or not allowed(u): continue
        seen_maps.add(u)
        try:
            root = ET.fromstring(read(u))
            for el in root:
                loc = next((c.text for c in el if c.tag.split("}")[-1] == "loc"), None)
                if not loc or not allowed(loc): continue
                if el.tag.split("}")[-1] == "sitemap":
                    if cfg.get("shopify_product_pages") and not urllib.parse.urlsplit(loc).path.startswith("/sitemap_products_"):
                        continue
                    maps.append(loc)
                elif el.tag.split("}")[-1] == "url": urls[loc] = None
        except Exception as exc: print(f"[{cfg['name']}] sitemap {u}: {exc}")
    # Public navigation and search pages supplement sitemap discovery.
    seeds = [] if cfg.get("shopify_product_pages") or cfg.get("product_sitemaps_only") else [
        base + path for path in cfg.get("discovery_paths", ("", "/collections/all", "/search?q=creed",
                                                           "/search.php?search_query=creed", "/search?query=aventus"))
    ]
    for u in seeds:
        if not allowed(u): continue
        try:
            for href in StoreHTML(read(u)).links:
                link = urllib.parse.urljoin(u, href).split("#")[0]
                if allowed(link) and any(k in urllib.parse.urlsplit(link).path.lower() for k in cfg.get("url_include", ("/product",))): urls[link] = None
        except Exception as exc: print(f"[{cfg['name']}] discovery {u}: {exc}")
    def product_candidate(u):
        path = urllib.parse.urlsplit(u).path.lower()
        if re.match(r"^/[a-z]{2}(?:-[a-z]{2})?/products/", path): return False
        if urllib.parse.urlsplit(u).query: return False
        if path.endswith("/products.html"): return False
        if cfg["name"] == "MaxAroma" and re.search(r"/(?:myaccount|order-history|wish-category|site-page|login|cart|checkout)(?:[/.]|$)", path): return False
        return any(k in path for k in cfg.get("url_include", ("/product",))) and path.strip("/") != ""
    urls = {u: None for u in urls if product_candidate(u)}
    def priority(u):
        t = u.lower()
        return (0 if "aventus" in t else 1 if any(x in t for x in ("creed", "xerjoff", "marly", "tom-ford", "dior")) else 2, 0 if any(k in t for k in cfg.get("url_include", ())) else 1, u)
    limit = int(os.environ.get("PUBLIC_PRODUCT_LIMIT", "500"))
    limit = min(limit, cfg.get("product_limit", limit))
    failures = 0
    for u in sorted(urls, key=priority)[:limit]:
        if not allowed(u): continue
        try:
            html = read(u)
            if cfg["name"] == "BeautyLIV":
                ingest_beautyliv_product(html, u, cfg, bottles, decants)
                time.sleep(.25)
                continue
            if cfg.get("shopify_product_pages"):
                ingest_public_shopify_product(html, u, cfg, bottles, decants)
                time.sleep(.5)
                continue
            for p in _extract_public_products(html):
                title = str(p.get("name") or "")
                brand = p.get("brand") or ""
                if isinstance(brand, dict): brand = brand.get("name", "")
                if not is_strict_cj_fragrance(title) and not (parse_single_size_ml(title) > 0 and resolve_house(str(brand), title).lower() in {h.lower() for h in KNOWN_HOUSES} and not NON_FRAGRANCE_RE.search(title)): continue
                house = resolve_house(str(brand), title)
                name, slug = normalize_title(title, house, str(brand))
                offers = p.get("offers") or []
                if isinstance(offers, dict): offers = [offers]
                for off in offers:
                    if not isinstance(off, dict): continue
                    if str(off.get("availability", "")).lower().split("/")[-1] not in {"instock", "in stock", "in_stock"}: continue
                    if off.get("priceCurrency") != "USD": continue
                    if str(off.get("@type", "")).endswith("AggregateOffer"): continue
                    try: price = float(off.get("price"))
                    except (ValueError, TypeError): continue
                    variant = str(off.get("name") or p.get("size") or "")
                    if excluded_condition(title, variant) or unsupported_format(title + " " + variant) or NON_FRAGRANCE_RE.search(variant): continue
                    if conflicting_concentrations(title, variant, house, str(brand)): continue
                    name, slug = normalize_title(title, house, str(brand), variant)
                    ml = resolve_variant_size_ml(title, variant, price)
                    link = urllib.parse.urljoin(u, off.get("url") or p.get("url") or u)
                    if not local(link): continue
                    images = p.get("image") or []
                    if isinstance(images, str): images = [images]
                    images = [x for x in images if isinstance(x, str) and x.startswith("http")] if isinstance(images, list) else []
                    offer = {"store": cfg["name"], "price": round(price,2), "isAffiliate": False, "badge": "Vetted", "url": link, "gtin": extract_gtin(off) or (extract_gtin(p) if len(offers) == 1 else None)}
                    common = {"slug": slug, "name": name, "house": house, "notes": [], "images": images}
                    if is_valid_full_bottle(title, variant, ml, price, classify_tier(house)):
                        bottles.append({**common, "tier": classify_tier(house), "size_ml": ml, "is_tester": "tester" in (title+variant).lower(), "retail": 0, "offer": offer})
                    elif 1 <= ml <= MAX_DECANT_ML and 4 <= price <= 85:
                        decants.append({**common, "slug": "decant-"+slug, "option": {**offer, "ml": ml, "label": f"{ml}ml Sample"}})
        except Exception as exc:
            failures += 1
            if failures <= 5: print(f"[{cfg['name']}] product {u}: {exc}")
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (403, 429):
                DEGRADED.add(cfg["name"]); break
        time.sleep(.25)
    if not bottles and not decants:
        DEGRADED.add(cfg["name"])
    print(f"[{cfg['name']}] public discovered={len(urls)} limit={limit} failures={failures} bottles={len(bottles)} samples={len(decants)}")
    return bottles, decants


NOSE_PARIS_NAME = "Nose Paris"
NOSE_PARIS_URL = "https://noseparis.com"
NOSE_PARIS_PERFUMES = NOSE_PARIS_URL + "/en/shop/perfumes"


def nose_paris_product(html, url, eur_to_usd, bottles, decants):
    page = StoreHTML(html)
    product = next(iter(_extract_public_products(html, page)), {})
    name, house = product.get("name"), product.get("brand")
    if not isinstance(name, str) or not isinstance(house, str):
        return False
    offers = product.get("offers", [])
    if isinstance(offers, dict):
        offers = [offers]
    variants = []
    concentrations_by_sku = {"EDP": "EDP", "EDT": "EDT", "EDC": "EDC",
                             "PARFUM": "Parfum", "EXTRAIT": "Extrait"}
    for offer in offers:
        sku = str(offer.get("sku") or "")
        match = re.fullmatch(r"([PS])-[A-Z0-9]+-([A-Z0-9]+)-(\d+(?:[.,]\d+)?)ml", sku, re.I)
        if not match or offer.get("priceCurrency") != "EUR":
            continue
        kind, concentration, volume = match.groups()
        label = f"{volume.replace(',', '.')} ml {concentrations_by_sku.get(concentration.upper(), '')}"
        if kind.upper() == "S":
            label += " Sample"
        variants.append({
            "id": sku, "title": label, "price": offer.get("price"),
            "available": str(offer.get("availability") or "").rstrip("/").endswith("/InStock")
        })
    if not variants:
        return True

    config = {}
    for block in page.configs:
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("sku") and data.get("attributes"):
            config = data
            break
    variant_urls = {}
    for product_id, sku in config.get("sku", {}).items():
        choices = {
            attribute["code"]: option["id"]
            for attribute in config["attributes"].values()
            for option in attribute["options"]
            if product_id in option.get("products", [])
        }
        if choices:
            variant_urls[sku] = f"{url}?{urllib.parse.urlencode(choices)}"

    # Adapt the public structured data to the common offer validator.
    image = product.get("image")
    images = image if isinstance(image, list) else [image] if isinstance(image, str) else []
    cfg = {"name": NOSE_PARIS_NAME, "domain": "noseparis.com", "is_affiliate": False,
           "url_template": NOSE_PARIS_URL, "badge": "Store"}
    new_bottles, new_decants = [], []
    _ingest_shopify_product({
        "title": name, "vendor": house, "handle": url.rsplit("/", 1)[-1],
        "images": [{"src": image} for image in images], "variants": variants,
    }, cfg, eur_to_usd, new_bottles, new_decants)
    prices_by_sku = {variant["id"]: variant["price"] for variant in variants}
    for offer in [b["offer"] for b in new_bottles] + [d["option"] for d in new_decants]:
        sku = offer["sourceKey"].split(":", 1)[1]
        destination = variant_urls.get(sku, url)
        offer.update(url=destination, productUrl=destination, priceEur=float(prices_by_sku[sku]))
    bottles.extend(new_bottles)
    decants.extend(new_decants)
    return True


def fetch_nose_paris():
    def read(url):
        return _read_url_bytes(url, timeout=20, headers=BROWSER_FALLBACK_HEADERS).decode("utf-8", "replace")

    bottles, decants = [], []
    try:
        fx = json.loads(_read_url_bytes("https://open.er-api.com/v6/latest/EUR", timeout=10))
        rate = float(fx["rates"]["USD"])
        if not 0.7 <= rate <= 1.6:
            raise ValueError("Invalid EUR to USD rate")

        urls, visited = {}, set()
        listing = NOSE_PARIS_PERFUMES
        while listing and listing not in visited:
            visited.add(listing)
            page = StoreHTML(read(listing))
            if not page.product_links:
                raise ValueError("Perfume listings missing")
            for url in page.product_links:
                if re.fullmatch(r"https://noseparis.com/en/[a-zA-Z0-9_-]+", url):
                    urls[url] = None
            listing = page.next_page
            if listing and not re.fullmatch(re.escape(NOSE_PARIS_PERFUMES) + r"\?p=\d+", listing):
                raise ValueError("Unexpected perfume pagination link")
        if not urls:
            raise ValueError("No perfume listings found")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        DEGRADED.add(NOSE_PARIS_NAME)
        print(f"[Nose Paris] Catalog unavailable: {exc}")
        return bottles, decants

    def read_product(url):
        try:
            return read(url)
        except OSError as exc:
            return exc

    print(f"[Nose Paris] Discovered {len(urls)} perfume listings")
    failures = 0
    pending = list(urls)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for start in range(0, len(pending), 4):
            batch = pending[start:start + 4]
            for url, result in zip(batch, pool.map(read_product, batch)):
                if isinstance(result, urllib.error.HTTPError) and result.code in (403, 429):
                    DEGRADED.add(NOSE_PARIS_NAME)
                    print(f"[Nose Paris] Access stopped: HTTP {result.code}")
                    return bottles, decants
                if isinstance(result, OSError) or not nose_paris_product(result, url, rate, bottles, decants):
                    failures += 1
            time.sleep(0.2)
    if failures:
        DEGRADED.add(NOSE_PARIS_NAME)
    print(f"[Nose Paris] Collected {len(bottles)} full bottles and {len(decants)} samples; {failures} pages unavailable")
    return bottles, decants


def fetch_public_non_affiliate_stores():
    bottles, decants = [], []
    for cfg in PUBLIC_STORES:
        b,d = scrape_public_store(cfg)
        bottles.extend(b); decants.extend(d)
    b, d = fetch_nose_paris()
    bottles.extend(b)
    decants.extend(d)
    return bottles, decants


def browser_bottle_payloads(catalog):
    fragrances = catalog["fragrances"]
    midpoint = (len(fragrances) + 1) // 2
    first = {key: value for key, value in catalog.items() if key != "decants"}
    first.update(fragrances=fragrances[:midpoint], hasMoreBottles=True)
    second = {"updatedAt": catalog["updatedAt"], "fragrances": fragrances[midpoint:]}
    return first, second


def ingest_jomashop_items(items):
    bottles, decants = [], []
    for item in items:
        sku = item["sku"]
        source_key = f"Jomashop:{sku}"
        OBSERVED_SOURCE_KEYS.add(source_key)
        details = (item.get("moredetails") or {}).get("more_details_text") or {}
        raw_title = (item.get("name_wout_brand") or item.get("name") or "").strip()
        vendor = (details.get("manufacturer") or "").strip()
        url_key = item.get("url_key") or ""
        minimum = ((item.get("price_range") or {}).get("minimum_price") or {})
        cost = minimum.get("final_price") or {}
        price = cost.get("value")
        if (item.get("stock_status") != "IN_STOCK" or details.get("department") != "Fragrances" or not vendor
                or not re.fullmatch(r"[a-zA-Z0-9_-]+", url_key) or not raw_title
                or item.get("is_preowned") or excluded_condition(raw_title) or unsupported_format(raw_title)
                or NON_FRAGRANCE_RE.search(raw_title)
                or cost.get("currency") != "USD" or not isinstance(price, (int, float))
                or not math.isfinite(price) or not 0 < price <= 3000):
            continue

        title = re.sub(r"^(?:men['’]s|women['’]s|ladies|unisex)\s+", "", raw_title, flags=re.I)
        title = re.sub(r"\s+(?:fragrances?(?:\s+\d{8,14})?|\d{8,14})$", "", title, flags=re.I)
        title = re.sub(r"\beau de perfume\b", "EDP", title, flags=re.I)
        size = resolve_variant_size_ml(title)
        if size >= MIN_BOTTLE_ML and abs(size - round(size)) <= 0.15:
            size = round(size)
        house = resolve_house("Giorgio Armani" if vendor.casefold() == "emporio armani" else vendor, title)
        name, slug = normalize_title(title, house, vendor)
        if not name or not slug:
            continue
        product_url = f"{JOMASHOP_ORIGIN}/{url_key}.html"
        affiliate_url = JOMASHOP_AFFILIATE_URL + "?" + urllib.parse.urlencode({"url": product_url})
        offer = {
            "store": "Jomashop", "price": round(price, 2), "isAffiliate": True,
            "badge": "Partner", "url": affiliate_url, "productUrl": product_url,
            "sourceKey": source_key, "gtin": valid_gtin(item.get("upc_code")),
            "rawTitle": raw_title,
        }
        coupon = verified_coupon(item, minimum)
        if coupon:
            offer["coupon"] = coupon
        gallery = sorted(item.get("media_gallery") or [], key=lambda image: image.get("position") or 0)
        images = [size["url"] for image in gallery for size in (image.get("sizes") or [])
                  if str(size.get("url") or "").startswith("https://")][:2]
        tier = classify_tier(house)
        if 1 <= size <= MAX_DECANT_ML and 4 <= price <= 85:
            decants.append({"slug": f"decant-{slug}", "house": house, "name": name, "notes": [], "images": images,
                            "option": {**offer, "ml": size, "label": f"{size}ml Sample"}})
        elif is_valid_full_bottle(title, "", size, price, tier):
            retail = item.get("msrp") or 0
            bottles.append({"slug": slug, "house": house, "name": name, "tier": tier, "notes": [], "images": images,
                            "size_ml": size, "is_tester": bool(item.get("is_tester")) or "tester" in raw_title.lower(),
                            "retail": round(retail) if isinstance(retail, (int, float)) and retail > price else 0,
                            "offer": offer})
    return bottles, decants


def fetch_jomashop():
    try:
        return ingest_jomashop_items(fetch_fragrances())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        DEGRADED.add("Jomashop")
        print(f"[Jomashop] Storefront unavailable: {exc}")
        return [], []


def carry_forward_other_retailers(previous, retailer):
    bottles = [
        dict(slug=frag["id"], house=frag["house"], name=frag["name"], tier=frag["tier"],
             notes=frag.get("notes", []), images=frag.get("images", []), size_ml=size["ml"],
             is_tester=size["isTester"], retail=size["retail"], offer=offer)
        for frag in previous["fragrances"] for size in frag["sizes"] for offer in size["offers"]
        if offer["store"] != retailer
    ]
    decants = [
        dict(slug=sample["id"], house=sample["house"], name=sample["name"],
             notes=sample.get("notes", []), images=sample.get("images", []), option=offer)
        for sample in previous["decants"] for offer in sample["options"]
        if offer["store"] != retailer
    ]
    return bottles, decants


def build_catalog(only_retailer=None):
    global NOW
    NOW = datetime.now(timezone.utc).isoformat()
    DEGRADED.clear(); IDENTITIES.clear(); OBSERVED_SOURCE_KEYS.clear()
    previous = {}
    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, encoding="utf-8") as f: previous = json.load(f)
    if os.path.exists(IDENTITY_FILE):
        with open(IDENTITY_FILE, encoding="utf-8") as f: IDENTITIES.update(json.load(f))
    history = {}
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            history = json.load(f)

    if only_retailer:
        all_bottles, all_decants = carry_forward_other_retailers(previous, only_retailer)
        DEGRADED.update(set(previous.get("degradedStores", [])) - {only_retailer})
    else:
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

        feed_b, feed_d = fetch_feed_only_stores()
        all_bottles.extend(feed_b)
        all_decants.extend(feed_d)

        pub_b, pub_d = fetch_public_non_affiliate_stores()
        all_bottles.extend(pub_b)
        all_decants.extend(pub_d)

    refreshed_retailer = only_retailer or "Jomashop"
    if refreshed_retailer == "Jomashop":
        new_bottles, new_decants = fetch_jomashop()
    else:
        cfg = next(cfg for cfg in PUBLIC_STORES if cfg["name"] == refreshed_retailer)
        new_bottles, new_decants = scrape_public_store(cfg)
    jomashop_unavailable = "Jomashop" in DEGRADED
    if only_retailer and (not new_bottles or only_retailer in DEGRADED):
        raise RuntimeError(f"{only_retailer} refresh incomplete; existing catalog retained")
    if only_retailer:
        NOW = datetime.now(timezone.utc).isoformat()
    if new_bottles or new_decants:
        all_bottles = [e for e in all_bottles if e["offer"]["store"] != refreshed_retailer] + new_bottles
        all_decants = [d for d in all_decants if d["option"]["store"] != refreshed_retailer] + new_decants

    all_bottles = [e for e in all_bottles if not is_blocked_offer(e["offer"])]
    all_decants = [d for d in all_decants if not is_blocked_offer(d["option"])]
    quarantine_contaminated_history(history)
    for e in (new_bottles if only_retailer else all_bottles):
        e['offer']['lastSeenAt'] = NOW
        remember_identity(e)
    if not only_retailer:
        match_gtins(all_bottles)
    for d in (new_decants if only_retailer else all_decants):
        house, name, fid = identity(d["house"], d["name"])
        d.update(house=house, name=name, slug="decant-" + fid)
        d['option']['lastSeenAt'] = NOW
        remember_identity(dict(offer=d['option'], house=d['house'], name=d['name'], slug=d['slug'], size_ml=d['option']['ml'], is_tester=False))
    if not only_retailer:
        restore_stale(previous, all_bottles, all_decants, jomashop_unavailable=jomashop_unavailable)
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
        if store not in s_bucket["offers_by_store"] or (bool(entry["offer"].get("stale")), entry["offer"]["price"]) < (bool(s_bucket["offers_by_store"][store].get("stale")), s_bucket["offers_by_store"][store]["price"]):
            s_bucket["offers_by_store"][store] = entry["offer"]

    grouped_bottles = merge_catalog_for_comparison(grouped_bottles)

    # Carry over a single unambiguous history series for a renamed identity.
    # Keep separate histories when more than one old series could supply it.
    renamed_history = {}
    for key in list(history):
        slug, separator, size = key.partition(":")
        target = "creed-aventus-for-her" if slug == "creed-aventus-for-her-edp-for-her" else normalize_listing_id(slug)
        if separator and target != slug and size in grouped_bottles.get(target, {}).get("sizes_map", {}):
            renamed_history.setdefault(f"{target}:{size}", []).append(key)
    for target, keys in renamed_history.items():
        if len(keys) == 1:
            history.setdefault(target, dict(history[keys[0]]))
    final_fragrances = []
    store_offer_counts = {s: 0 for s in ALL_VETTED_STORES}

    for slug, frag in grouped_bottles.items():
        sizes_list = []
        sorted_sizes = sorted(
            frag["sizes_map"].items(),
            key=lambda x: (x[1]["isTester"], -x[1]["ml"])
        )
        for s_key, s_data in sorted_sizes:
            offers = sorted(s_data["offers_by_store"].values(), key=lambda o: (bool(o.get("stale")), o["price"]))
            if not offers:
                continue

            for off in offers:
                st_name = off["store"]
                store_offer_counts[st_name] = store_offer_counts.get(st_name, 0) + 1

            fresh = [o for o in offers if not o.get("stale")]
            low_now = min(o["price"] for o in (fresh or offers))
            high_now = max(o["price"] for o in (fresh or offers))
            hist_key = f"{slug}:{s_key}"
            prev = history.get(hist_key, {"low": low_now, "high": high_now, "avg": low_now, "samples": 0})

            samples = min(prev["samples"] + 1, 180)
            rolling_avg = round(((prev["avg"] * (samples - 1)) + low_now) / samples, 2)
            hist_low = min(prev["low"], low_now)
            hist_high = max(prev["high"], high_now)
            if not only_retailer and fresh and not any(o.get("stale") for o in offers) and not any(o["store"] in DEGRADED for o in fresh): history[hist_key] = {"low": hist_low, "high": hist_high, "avg": rolling_avg, "samples": samples}
            else: hist_low, hist_high, rolling_avg = prev["low"], prev["high"], prev["avg"]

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
        if key not in grouped_decants[slug]["options_map"] or (bool(opt.get("stale")), opt["price"]) < (bool(grouped_decants[slug]["options_map"][key].get("stale")), grouped_decants[slug]["options_map"][key]["price"]):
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

    # Preserve old history keys; changed identities start fresh.
    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, encoding="utf-8") as f: previous = json.load(f)
        old_count = len(previous.get("fragrances", []))
        if old_count and len(final_fragrances) < old_count * 0.7:
            raise RuntimeError("Catalog quality gate: more than 30% of cards lost; previous files retained")

    payload = {
        "updatedAt": previous["updatedAt"] if only_retailer else datetime.now(timezone.utc).isoformat(),
        "totalFragrances": len(final_fragrances),
        "totalDecants": len(final_decants),
        "storeCounts": store_offer_counts,
        "fragrances": final_fragrances,
        "decants": final_decants,
    }
    payload["schemaVersion"] = 5
    payload["matchingVersion"] = "5.2"
    payload["degradedStores"] = sorted(DEGRADED)
    payload["freshStoreCounts"] = dict(Counter(o["store"] for f in final_fragrances for s in f["sizes"] for o in s["offers"] if not o.get("stale")))
    print("[Identity audit] raw bottle offers:", len(all_bottles), "canonical cards:", len(final_fragrances), "GTINs:", sum(bool(o.get("gtin")) for f in final_fragrances for z in f["sizes"] for o in z["offers"]), "stale:", sum(bool(o.get("stale")) for f in final_fragrances for z in f["sizes"] for o in z["offers"]))
    bottle_payload, more_bottles = browser_bottle_payloads(payload)
    decant_payload = {'updatedAt':payload['updatedAt'], 'decants':final_decants}
    for path, data in ((HISTORY_FILE, history), (OUTPUT_FILE, payload), (IDENTITY_FILE, IDENTITIES), ('bottles.json', bottle_payload), ('bottles-more.json', more_bottles), ('decants.json', decant_payload)):
        with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump(data, f, separators=(",", ":"))
    for path in (HISTORY_FILE, OUTPUT_FILE, IDENTITY_FILE, "bottles.json", "bottles-more.json", "decants.json"): os.replace(path + ".tmp", path)
    print("[Audit] multi-store same-size cards:", sum(any(len(z["offers"]) > 1 for z in f["sizes"]) for f in final_fragrances))
    for f in final_fragrances:
        if f["house"].lower() == "creed" and "aventus" in f["name"].lower(): print("[Aventus audit]", f["name"], [(z["label"], [o["store"] for o in z["offers"]]) for z in f["sizes"]])

    print(f"\n=== STORE COVERAGE REPORT ({len(ALL_VETTED_STORES)} vetted stores) ===")
    sample_counts = {st: sum(o["store"] == st for d in final_decants for o in d["options"]) for st in ALL_VETTED_STORES}
    for st in ALL_VETTED_STORES:
        cnt = store_offer_counts.get(st, 0)
        status = "OK" if cnt > 0 else "0 OFFERS"
        print(f"  - {st:<24}: {cnt:>5} bottle offers | {sample_counts[st]:>5} sample offers [{status}]")
    print(f"Coverage: {sum(store_offer_counts.get(st, 0) > 0 for st in ALL_VETTED_STORES)}/{len(ALL_VETTED_STORES)} stores with full bottles")
    print(f"Saved {len(final_fragrances)} full bottles and {len(final_decants)} decants to {OUTPUT_FILE}")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--jomashop-only", action="store_true", help="Refresh Jomashop against the existing catalog")
    parser.add_argument("--perfume-spot-only", action="store_true", help="Refresh The Perfume Spot against the existing catalog")
    args = parser.parse_args()
    if args.jomashop_only and args.perfume_spot_only:
        parser.error("Choose one retailer per targeted refresh")
    retailer = "Jomashop" if args.jomashop_only else "The Perfume Spot" if args.perfume_spot_only else None
    build_catalog(only_retailer=retailer)
