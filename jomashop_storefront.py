"""Read Jomashop's public fragrance category, including its SKU-level coupons."""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ORIGIN = "https://www.jomashop.com"
AFFILIATE_URL = "https://www.dpbolvw.net/click-101227765-17045057"
CATEGORY = "5869"
PAGE_SIZE = 60
QUERY_HASH = "867c9c015468f3f6923976995b4b785057fc9eb07701e812a82763211d7a3f72"


def fetch_page(page):
    variables = {"currentPage": page, "id": CATEGORY, "onServer": True, "pageSize": PAGE_SIZE,
                 "filter": {"category_id": {"eq": CATEGORY}}, "sort": {}}
    extensions = {"persistedQuery": {"version": 1, "sha256Hash": QUERY_HASH}}
    query = urllib.parse.urlencode({
        "operationName": "category",
        "variables": json.dumps(variables, separators=(",", ":")),
        "extensions": json.dumps(extensions, separators=(",", ":")),
    })
    request = urllib.request.Request(ORIGIN + "/graphql?" + query, headers={"Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                result = json.load(response)
            products = result["data"]["products"]
            if result.get("errors") or products["page_info"]["current_page"] != page:
                raise ValueError("Unexpected category response")
            return products
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or attempt == 2:
                raise
        except (TimeoutError, urllib.error.URLError):
            if attempt == 2:
                raise
        time.sleep(1 + attempt)


def fetch_fragrances():
    first = fetch_page(1)
    total = first["total_count"]
    pages = first["page_info"]["total_pages"]
    if not (1 <= pages <= 900 and total > 0):
        raise ValueError("Unexpected fragrance category size")
    items = {item["sku"]: item for item in first["items"] if item and item.get("sku")}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for start in range(2, pages + 1, 4):
            batch = range(start, min(start + 4, pages + 1))
            for result in pool.map(fetch_page, batch):
                if not result["items"]:
                    raise ValueError("Empty fragrance category page")
                items.update((item["sku"], item) for item in result["items"] if item and item.get("sku"))
            time.sleep(0.25)
    if len(items) < total * 0.98:
        raise ValueError(f"Category scan returned {len(items)} of {total} expected SKUs")
    print(f"[Jomashop] Read {len(items)} unique SKUs across {pages} pages (reported total {total})")
    return list(items.values())


def verified_coupon(item, minimum_price):
    promo = item.get("promotext_data_info") or {}
    plp = minimum_price.get("plp_price") or {}
    cost = minimum_price.get("final_price") or {}
    code = promo.get("promotext_code")
    base, after = cost.get("value"), plp.get("now_price")
    if (plp.get("has_coupon") != 1 or not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{2,32}", code)
            or promo.get("promotext_platform") not in (None, "", "all", "web", "website")
            or promo.get("promotext_visibility") not in (None, "", "all")
            or not isinstance(base, (float, int)) or not isinstance(after, (float, int))
            or not 0 < after < base or cost.get("currency") != "USD"):
        return None
    return {"code": code.upper(), "price": round(after, 2)}
