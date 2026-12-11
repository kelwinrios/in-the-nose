"""Build the search catalog and on-demand fragrance data from the synced snapshot."""
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path


def write(path, data):
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def bucket(slug):
    return f"{sum(ord(char) * (index + 1) for index, char in enumerate(slug)) % 64:02x}"


AUDIENCE_PATTERNS = {
    "men": re.compile(r"\b(?:for (?:men|man|him)|pour hommes?|men['’]s|mens|masculine|herren)\b|\bmen\s*$", re.I | re.M),
    "women": re.compile(r"\b(?:for (?:women|woman|her)|pour femmes?|women['’]s|womens|feminine|damen)\b|\bwomen\s*$", re.I | re.M),
    "unisex": re.compile(r"\b(?:unisex|gender[- ]neutral|mixte|(?:men|man|male)\s*(?:and|or|&|/|\+)\s*(?:for\s+)?(?:women|woman|female)|(?:women|woman|female)\s*(?:and|or|&|/|\+)\s*(?:for\s+)?(?:men|man|male))\b", re.I),
}


def audience_labels(name, offers):
    explicit = {key for key, pattern in AUDIENCE_PATTERNS.items() if pattern.search(name)}
    if explicit:
        return {"unisex"} if "unisex" in explicit else explicit
    evidence = set()
    for offer in offers:
        title = "\n".join(part for part in (offer.get("rawTitle"), offer.get("rawVariant")) if isinstance(part, str))
        if AUDIENCE_PATTERNS["unisex"].search(title):
            evidence.add("unisex")
        else:
            evidence.update(key for key in ("men", "women") if AUDIENCE_PATTERNS[key].search(title))
    return evidence


def comparison_price(offer):
    price = offer["price"]
    coupon = offer.get("coupon")
    if offer["store"] == "Jomashop" and not offer.get("stale") and isinstance(coupon, dict):
        code, coupon_price = coupon.get("code"), coupon.get("price")
        if (isinstance(code, str) and re.fullmatch(r"[A-Z0-9_-]{2,32}", code)
                and type(coupon_price) in (int, float) and 0 < coupon_price <= price):
            return coupon_price
    return price


def bottle_name_key(fragrance):
    def compact(text):
        return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", text).casefold())

    return compact(fragrance["house"]), compact(fragrance["name"])


def verify_unique_bottles(fragrances):
    ids = set()
    names = set()
    for fragrance in fragrances:
        slug = fragrance["id"]
        name = bottle_name_key(fragrance)
        if slug in ids or name in names:
            raise ValueError(f"Duplicate bottle card: {slug}")
        ids.add(slug)
        names.add(name)


def consolidate_bottles(fragrances, redirects, listing_aliases):
    by_id = {row["id"]: row for row in fragrances}
    groups = defaultdict(list)
    for row in fragrances:
        slug = row["id"]
        target = redirects.get(slug, slug)
        canonical = by_id.get(target)
        if canonical is None:
            canonical = dict(row, id=target, name=listing_aliases.get(slug, (target, row["name"]))[1])
        groups[bottle_name_key(canonical)].append((canonical, row))

    merged = []
    for group in groups.values():
        canonical = group[0][0]
        if len(group) == 1 and canonical is group[0][1]:
            merged.append(canonical)
            continue

        sizes = {}
        images = []
        for row in [canonical, *(row for _, row in group if row is not canonical)]:
            if row["id"] != canonical["id"]:
                redirects[row["id"]] = canonical["id"]
            images.extend(image for image in row.get("images", []) if image not in images)
            for size in row["sizes"]:
                key = size["ml"], size["isTester"]
                saved = sizes.setdefault(key, dict(size, offers={}))
                saved["retail"] = max(saved["retail"], size["retail"])
                for offer in size["offers"]:
                    store = offer["store"]
                    best = saved["offers"].get(store)
                    if best is None or (bool(offer.get("stale")), comparison_price(offer)) < (
                            bool(best.get("stale")), comparison_price(best)):
                        saved["offers"][store] = offer
        for size in sizes.values():
            size["offers"] = sorted(size["offers"].values(),
                                    key=lambda offer: (bool(offer.get("stale")), comparison_price(offer)))
        merged.append(dict(canonical, images=images[:5],
                           sizes=sorted(sizes.values(), key=lambda size: (size["isTester"], -size["ml"]))))

    print(f"Bottle identity audit: {len(fragrances) - len(merged)} duplicate rows merged; {len(merged)} unique cards.")
    return merged


def publish_catalog(catalog, root, redirects):
    verify_unique_bottles(catalog["fragrances"])
    barcodes = defaultdict(set)
    for fragrance in catalog["fragrances"]:
        for size in fragrance["sizes"]:
            for offer in size["offers"]:
                if offer.get("gtin"):
                    barcodes[offer["gtin"]].add(fragrance["id"])
    # A shared barcode can be a retailer error; surface these cases without merging releases.
    for cards in sorted({tuple(sorted(ids)) for ids in barcodes.values() if len(ids) > 1}):
        print("Shared barcode across bottle cards (review): " + ", ".join(cards))
    target = root / "shopping"
    target.mkdir(exist_ok=True)
    detail = {f"{index:02x}": {} for index in range(64)}
    index = []
    sample_ids = set()
    available_sample_ids = set()
    alert_prices = {}
    audiences = {}
    for sample in catalog["decants"]:
        slug = sample["id"].removeprefix("decant-")
        sample_ids.add(slug)
        if any(not offer.get("stale") for offer in sample["options"]):
            available_sample_ids.add(slug)
        audiences.setdefault(slug, set()).update(audience_labels(sample["name"], sample["options"]))
        detail[bucket(slug)].setdefault(slug, {}).setdefault("samples", []).append(sample)

    for fragrance in catalog["fragrances"]:
        slug = fragrance["id"]
        offers = (offer for size in fragrance["sizes"] for offer in size["offers"])
        audiences.setdefault(slug, set()).update(audience_labels(fragrance["name"], offers))
        detail[bucket(slug)].setdefault(slug, {})["bottle"] = fragrance
        for size in fragrance["sizes"]:
            fresh = [comparison_price(offer) for offer in size["offers"] if not offer.get("stale")]
            if fresh:
                condition = "tester" if size["isTester"] else "retail"
                alert_prices[f'{slug}:{size["ml"]:g}-{condition}'] = min(fresh)
        sizes = [
            [
                size["ml"], size["label"], size["isTester"], size["retail"],
                size["histLow"], size["histHigh"], size["rollingAvg"],
                [[offer["store"], offer["price"], int(bool(offer.get("isAffiliate"))) +
                  2 * int(bool(offer.get("stale")))] + ([offer["coupon"]] if offer.get("coupon") else [])
                 for offer in size["offers"]],
            ]
            for size in fragrance["sizes"]
        ]
        index.append([slug, fragrance["name"], fragrance["house"], fragrance["tier"],
                      fragrance.get("images", [])[:3], sizes, fragrance.get("notes", [])])

    for key, records in detail.items():
        write(target / f"detail-{key}.json", {"updatedAt": catalog["updatedAt"], "records": records})
    slugs = {row[0] for row in index} | sample_ids
    redirects = {alias: target for alias, target in redirects.items() if target in slugs and alias not in slugs}
    write(target / "index.json", {
        "updatedAt": catalog["updatedAt"], "bottles": index, "sampleIds": sorted(available_sample_ids),
        "redirects": redirects,
        "audiences": {slug: sorted(labels) for slug, labels in audiences.items() if labels},
    })

    aliases_by_slug = {}
    for alias, slug in redirects.items():
        aliases_by_slug.setdefault(slug, []).append(alias)
    for key, price in list(alert_prices.items()):
        slug, size = key.rsplit(":", 1)
        for alias in aliases_by_slug.get(slug, []):
            alert_prices[f"{alias}:{size}"] = price
    write(target / "alert-prices.json", alert_prices)
    write(target / "redirects.json", redirects)

    slugs = sorted(slugs)
    urls = "".join(f"<url><loc>https://inthenose.co/fragrance/{slug}</loc></url>" for slug in slugs)
    (root / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n',
        encoding="utf-8",
    )


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    from sync_catalog import CATALOG_ALIASES, IDENTITY_ALIASES, normalize_listing_id

    redirects = {alias: target for alias, (target, _) in CATALOG_ALIASES["listings"].items()}
    for name in IDENTITY_ALIASES["creed"]:
        if "aventus" not in name:
            continue
        slug = "creed-" + name.replace(" ", "-")
        canonical = normalize_listing_id(slug)
        if slug != canonical:
            redirects[slug] = canonical
    redirects["creed-aventus-for-her-edp-for-her"] = "creed-aventus-for-her"
    catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    catalog["fragrances"] = consolidate_bottles(catalog["fragrances"], redirects, CATALOG_ALIASES["listings"])
    # Resolve aliases whose target was itself consolidated.
    redirects = {alias: redirects.get(target, target) for alias, target in redirects.items()}
    for sample in catalog["decants"]:
        slug = sample["id"].removeprefix("decant-")
        if slug in redirects:
            sample["id"] = "decant-" + redirects[slug]
    publish_catalog(catalog, root, redirects)
