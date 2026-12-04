"""Build the search catalog and on-demand fragrance data from the synced snapshot."""
import json
from pathlib import Path


def write(path, data):
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def bucket(slug):
    return f"{sum(ord(char) * (index + 1) for index, char in enumerate(slug)) % 64:02x}"


def publish_catalog(catalog, root):
    target = root / "shopping"
    target.mkdir(exist_ok=True)
    detail = {f"{index:02x}": {} for index in range(64)}
    index = []
    sample_ids = set()
    alert_prices = {}
    for sample in catalog["decants"]:
        slug = sample["id"].removeprefix("decant-")
        sample_ids.add(slug)
        detail[bucket(slug)].setdefault(slug, {}).setdefault("samples", []).append(sample)

    for fragrance in catalog["fragrances"]:
        slug = fragrance["id"]
        detail[bucket(slug)].setdefault(slug, {})["bottle"] = fragrance
        for size in fragrance["sizes"]:
            fresh = [offer["price"] for offer in size["offers"] if not offer.get("stale")]
            if fresh:
                condition = "tester" if size["isTester"] else "retail"
                alert_prices[f'{slug}:{size["ml"]:g}-{condition}'] = min(fresh)
        sizes = [
            [
                size["ml"], size["label"], size["isTester"], size["retail"],
                size["histLow"], size["histHigh"], size["rollingAvg"],
                [[offer["store"], offer["price"], int(bool(offer.get("isAffiliate"))) +
                  2 * int(bool(offer.get("stale")))] for offer in size["offers"]],
            ]
            for size in fragrance["sizes"]
        ]
        index.append([slug, fragrance["name"], fragrance["house"], fragrance["tier"],
                      fragrance.get("images", [])[:3], sizes, fragrance.get("notes", [])])

    for key, records in detail.items():
        write(target / f"detail-{key}.json", {"updatedAt": catalog["updatedAt"], "records": records})
    write(target / "index.json", {
        "updatedAt": catalog["updatedAt"], "bottles": index, "sampleIds": sorted(sample_ids),
    })

    write(target / "alert-prices.json", alert_prices)

    slugs = sorted({row[0] for row in index} | sample_ids)
    urls = "".join(f"<url><loc>https://inthenose.co/fragrance/{slug}</loc></url>" for slug in slugs)
    (root / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n',
        encoding="utf-8",
    )


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    publish_catalog(json.loads((root / "catalog.json").read_text(encoding="utf-8")), root)
