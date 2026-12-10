import json
import unittest
from pathlib import Path
from runpy import run_path
from collections import Counter
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
import sync_catalog as c


class CatalogIntegrity(unittest.TestCase):
    def setUp(self):
        c.OBSERVED_SOURCE_KEYS.clear()
        c.DEGRADED.clear()
        c.IDENTITIES.clear()
        c.NOW = datetime.now(timezone.utc).isoformat()

    def test_bottle_publish_merge_and_duplicate_gate(self):
        assets = run_path(str(Path(__file__).with_name("scripts") / "build-shopping-assets.py"))
        def bottle(slug, name, store, ml, tester=False):
            return dict(id=slug, name=name, house="Kilian", sizes=[
                dict(ml=ml, isTester=tester, retail=100, offers=[dict(store=store, price=50)])
            ])

        original = bottle("angels-share", "Angels Share EDP", "A", 50)
        alternate = bottle("angel-s-share", "Angel s Share EDP", "B", 50)
        tester = bottle("angel-s-share", "Angel s Share EDP", "A", 50, tester=True)
        edition = bottle("angels-share-extrait", "Angels Share Extrait", "A", 50)
        redirects = {}
        with self.assertRaisesRegex(ValueError, "Duplicate bottle card"):
            assets["verify_unique_bottles"]([original, alternate])
        merged = assets["consolidate_bottles"]([original, alternate, tester, edition], redirects, {})
        assets["verify_unique_bottles"](merged)
        self.assertEqual([row["id"] for row in merged], ["angels-share", "angels-share-extrait"])
        self.assertEqual(redirects, {"angel-s-share": "angels-share"})
        self.assertEqual([o["store"] for o in merged[0]["sizes"][0]["offers"]], ["A", "B"])
        self.assertTrue(merged[0]["sizes"][1]["isTester"])

    def test_perfume_spot_imports_from_product_sitemap(self):
        cfg = next(cfg for cfg in c.PUBLIC_STORES if cfg["name"] == "The Perfume Spot")
        root = "https://theperfumespot.com"
        product_url = root + "/aventus-by-creed-3-4-oz-edp-spray-for-men/"
        sitemap = root + "/xmlsitemap.php?type=products&page=1"
        product = {
            "@type": "Product", "name": "Creed Aventus 100 ml Eau de Parfum",
            "brand": {"name": "Creed"},
            "offers": {"@type": "Offer", "price": "299.99", "priceCurrency": "USD",
                       "availability": "https://schema.org/InStock"},
        }
        responses = {
            root + "/robots.txt": "User-agent: *\nDisallow:",
            sitemap: f"<urlset><url><loc>{product_url}</loc></url></urlset>",
            product_url: f'<script type="application/ld+json">{json.dumps(product)}</script>',
        }
        with patch.object(c, "_read_url_bytes", side_effect=lambda url, **_: responses[url].encode()), patch.object(c.time, "sleep"):
            bottles, samples = c.scrape_public_store(cfg)
        self.assertEqual(len(bottles), 1)
        self.assertEqual(bottles[0]["offer"]["url"], product_url)
        self.assertEqual(bottles[0]["offer"]["price"], 299.99)
        self.assertEqual(samples, [])

    def test_mancera_cedrat_boise_keeps_two_releases(self):
        for house in ("Mancera", "Mancera Parfums"):
            for name in ("Cedrat Boisé", "Cedrat Boise EDP"):
                self.assertEqual(c.identity(house, name), ("Mancera", "Cedrat Boise EDP", "mancera-cedrat-boise-edp"))
            for name in ("Cedrat Boise Intense EDP", "Cedrat Boise Intense Extrait", "Intense Cedrat Boise", "Intense Cedrat Boise EDP"):
                self.assertEqual(c.identity(house, name),
                                 ("Mancera", "Intense Cedrat Boise Extrait", "mancera-intense-cedrat-boise-extrait"))

    def test_concentration_and_flankers(self):
        ids = {c.normalize_title("Armaf Club De Nuit Intense", "Armaf", "Armaf", v)[1]
               for v in ("EDT 105ml", "EDP 105ml", "Pure Parfum 105ml")}
        self.assertEqual(len(ids), 3)
        self.assertTrue(c.conflicting_concentrations("EDT", "EDP", "Dior"))
        self.assertFalse(c.conflicting_concentrations("Christian Dior Sauvage EDT", "EDT 100ml", "Dior"))
        self.assertEqual(c.normalize_title("Christian Dior Sauvage EDT", "Dior")[1], "dior-sauvage-edt")
        self.assertNotEqual(c.normalize_title("Creed Aventus", "Creed")[1], c.normalize_title("Creed Aventus Cologne", "Creed")[1])
        self.assertEqual(c.normalize_title("Creed Aventus For Her Eau de Parfum for Women", "Creed")[1], "creed-aventus-for-her")

    def test_unisex_and_decimal(self):
        self.assertNotIn("for-her", c.normalize_title("Afnan Example For Man/Woman", "Afnan")[1])
        self.assertNotIn("for-her", c.normalize_title("Afnan Example for men and women", "Afnan")[1])
        self.assertEqual(c.parse_single_size_ml("0.06 oz / 1.7 ml"), 1.7)
        self.assertEqual(c.resolve_variant_size_ml("100ml", "1.7ml"), 1.7)
        self.assertTrue(c.unsupported_format("2ml x 9"))
        self.assertTrue(c.unsupported_format("Perfume Oil 100ml"))

    def test_barcodes(self):
        self.assertEqual(c.extract_gtin({"GTIN-13":"4006381333931"}), "04006381333931")
        self.assertIsNone(c.extract_gtin({"sku":"4006381333931"}))
        self.assertIsNone(c.extract_gtin({"barcode":"4006381333932"}))
        self.assertIsNone(c.variant_gtin({"barcode":"4006381333931","variants":[{}]}, {"barcode":"4006381333932"}))
        self.assertEqual(c.variant_gtin({"barcode":"4006381333931","variants":[{}]}, {}), "04006381333931")

    def test_stale_expiration_and_observed_unavailable(self):
        fresh = {"sourceKey":"A:1","lastSeenAt":c.NOW}
        self.assertTrue(c.can_restore_offer(fresh, {}))
        c.OBSERVED_SOURCE_KEYS.add("A:1")
        self.assertFalse(c.can_restore_offer(fresh, {}))
        expired = {"lastSeenAt":(datetime.now(timezone.utc)-timedelta(hours=49)).isoformat()}
        self.assertFalse(c.can_restore_offer(expired, {}))

    def test_jomashop_outage_preserves_last_seen_offer(self):
        old = {"store": "Jomashop", "sourceKey": "Jomashop:example",
               "lastSeenAt": (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()}
        self.assertFalse(c.can_restore_offer(old, {}))
        self.assertTrue(c.can_restore_offer(old, {}, jomashop_unavailable=True))
        self.assertFalse(c.can_restore_offer({**old, "store": "Other"}, {}, jomashop_unavailable=True))
        c.OBSERVED_SOURCE_KEYS.add(old["sourceKey"])
        self.assertFalse(c.can_restore_offer(old, {}, jomashop_unavailable=True))

    def test_scent_syndicate_config(self):
        cfg = c.AFFILIATE_CONFIG["scentsyndicate"]
        self.assertIn("Scent Syndicate", c.ALL_VETTED_STORES)
        self.assertTrue(cfg["shopify"])
        self.assertFalse(cfg["is_affiliate"])
        self.assertEqual(c.build_store_url(cfg, "example?variant=123"), "https://www.scentsyndicate.com/products/example?variant=123")

    def test_ingestion_and_affiliate(self):
        cfg = c.AFFILIATE_CONFIG["aromatrail"]
        p = {"title":"Creed Aventus","vendor":"Creed","handle":"aventus","variants":[
            {"id":1,"title":"100ml EDP","available":True,"price":"200"},
            {"id":2,"title":"100ml PRE-ORDER","available":True,"price":"100"},
            {"id":3,"title":"1.7ml EDP","available":True,"price":"8"},
            {"id":4,"title":"100ml","available":False,"price":"100"},
            {"id":5,"title":"100ml","available":"false","price":"100"}]}
        b,d=[],[]
        c._ingest_shopify_product(p,cfg,1,b,d,Counter())
        self.assertEqual(len(b),1)
        self.assertEqual(len(d),1)
        self.assertEqual(d[0]["option"]["ml"],1.7)
        self.assertIn("variant=1", b[0]["offer"]["productUrl"])
        self.assertIn("sca_ref=",b[0]["offer"]["url"])
        self.assertIn("Aromatrail:4",c.OBSERVED_SOURCE_KEYS)

    def test_deodorant_variants(self):
        cfg = c.AFFILIATE_CONFIG["perfumeonline"]
        product = {"title":"Xerjoff Erba Pura","vendor":"Xerjoff","handle":"xerjoff-sospiro-erba-pura","variants":[
            {"id":47468802670814,"title":"100ML DEO SPRAY","available":True,"price":"16.99"},
            {"id":123,"title":"100ML DEO SPRAY","available":True,"price":"12.99"},
            {"id":124,"title":"30ML EDP HAIR SPRAY","available":True,"price":"30"},
            {"id":125,"title":"100ML EDP","available":True,"price":"149.99"},
            {"id":126,"title":"100ML EDP TESTER","available":True,"price":"135"}]}
        b,d=[],[]
        c._ingest_shopify_product(product,cfg,1,b,d,Counter())
        self.assertEqual(len(b),2)
        self.assertEqual({x["offer"]["price"] for x in b},{149.99,135})
        self.assertFalse(d)
        self.assertTrue(c.is_blocked_offer({"store":"PerfumeOnline","productUrl":"https://perfumeonline.com/products/xerjoff-1861-renaissance?variant=47468705153246"}))
        self.assertFalse(c.can_restore_offer({"sourceKey":"PerfumeOnline:47468802670814","lastSeenAt":c.NOW},{}))
        self.assertFalse(c.unsupported_format("100ML EDP SPRAY"))
        self.assertTrue(c.unsupported_format("100ML DEO STICK"))

    def test_listing_wording_does_not_create_duplicate_cards(self):
        house = "Versace"
        names = ("Crystal Noir EDP For Her", "Crystal Noir For Her EDP", "Crystal Noir EDP For Her New In", "Crystal Noir For Her EDP New w Cap")
        canonical = "versace-crystal-noir-for-her-edp"
        for name in names:
            self.assertEqual(c.identity(house, name)[2], canonical)
        for name in ("Crystal Noir For Her EDT", "Crystal Noir Parfum For Her", "Crystal Noir For Him EDP",
                     "Crystal Noir Intense EDP For Her", "Crystal Noir EDP"):
            self.assertNotEqual(c.identity(house, name)[2], canonical)
        self.assertEqual(c.normalize_listing_id("versace-crystal-noir-edp-for-her-new-in"), canonical)

        def size(ml, tester, store):
            return {"ml": ml, "label": f"{ml}ml", "isTester": tester, "retail": 0,
                    "offers_by_store": {store: {"price": 50}}}

        rows = {index: {"house": house, "name": name, "images": [], "sizes_map": sizes}
                for index, (name, sizes) in enumerate(zip(names, [
                    {"90_retail": size(90, False, "A")},
                    {"90_retail": size(90, False, "B")},
                    {"90_tester": size(90, True, "C")},
                    {"50_retail": size(50, False, "D")},
                ]))}
        merged = c.merge_catalog_for_comparison(rows)
        self.assertEqual(set(merged), {canonical})
        sizes = merged[canonical]["sizes_map"]
        self.assertEqual(set(sizes), {"90_retail", "90_tester", "50_retail"})
        self.assertEqual(set(sizes["90_retail"]["offers_by_store"]), {"A", "B"})

    def test_creed_iris_debonair_without_concentration_matches_edp(self):
        canonical = "creed-iris-debonair-edp"
        self.assertEqual(c.normalize_title("Creed - Iris Debonair", "Creed", "Creed", "50ml")[1], canonical)
        self.assertEqual(c.normalize_title("Creed Iris Debonair EDP Unisex", "Creed")[1], canonical)
        self.assertEqual(c.normalize_listing_id("creed-iris-debonair"), canonical)
        self.assertNotEqual(c.normalize_title("Iris Debonair Extrait", "Creed")[1], canonical)

    def test_tuxedo_collection_and_scent_labels_share_identity(self):
        house = "Yves Saint Laurent"
        canonical = "yves-saint-laurent-tuxedo-edp"
        for title in (
            "Yves Saint Laurent Tuxedo Sharp Patchouli Eau De Parfum Spray",
            "Yves Saint Laurent Le Vestiaire Tuxedo Sharp Patchouli Eau de Parfum for Unisex",
            "Tuxedo — Le Vestiaire Des Parfums Eau de Parfum",
        ):
            with self.subTest(title=title):
                self.assertEqual(c.normalize_title(title, house)[1], canonical)
        self.assertNotEqual(c.normalize_title("Tuxedo EDP", "Lord Milano")[1], canonical)
        self.assertNotEqual(c.normalize_title("Tuxedo Extrait", house)[1], canonical)

    def test_percival_packaging_does_not_split_identity(self):
        house = "Parfums de Marly"
        canonical = "parfums-de-marly-percival-edp"
        for title in (
            "Parfums de Marly Percival 4.2oz Eau De Parfum Spray For Men New In Sealed Box",
            "PERCIVAL EDP New in",
            "Percival Eau de Parfum",
        ):
            with self.subTest(title=title):
                self.assertEqual(c.normalize_title(title, house)[1], canonical)
        self.assertNotEqual(c.normalize_title("Percival EDT", house)[1], canonical)

    def test_erba_pura_matches_same_release_only(self):
        for title in ("Xerjoff Erba Pura Eau de Parfum", "Erba Pura EDP New w Cap", "Erba Pura V Xerjoff Unisex EDP"):
            with self.subTest(title=title):
                self.assertEqual(c.normalize_title(title, "Xerjoff")[1], "xerjoff-erba-pura")
        self.assertNotEqual(c.normalize_title("Erba Pura Purple Parfum", "Xerjoff")[1], "xerjoff-erba-pura")
        self.assertNotEqual(c.normalize_title("Erba Pura Magica EDP", "Sospiro")[1], "xerjoff-erba-pura")

    def test_powerfully_retailer_spellings_share_one_identity(self):
        rows = [
            ("Armani Stronger With You Powerfully", "100ML EDP"),
            ("Emporio Armani – Stronger With You Powerfully Eau de Parfum", "50ML"),
            ("Emporio Armani Stronger With You Powerfully Eau de Parfum for Men", "3.3 oz / 100 ml"),
            ("Stronger With You Powerfully for Men EDP", "3.4 OZ / Regular Box"),
        ]
        ids = {c.normalize_title(title, "Giorgio Armani", "Giorgio Armani", variant)[1]
               for title, variant in rows}
        self.assertEqual(ids, {"giorgio-armani-stronger-with-you-powerfully-edp"})
        self.assertNotIn(c.normalize_title("Stronger With You Intensely EDP", "Giorgio Armani")[1], ids)

    def test_venba_page_joins_stock_and_size_by_variant(self):
        url = "https://www.venbafragrance.com/products/creed-aventus"
        variants = [
            {"id": 1, "public_title": "100 ml Retail Bottle", "price": 34999},
            {"id": 2, "public_title": "50 ml Tester", "price": 22999},
            {"id": 3, "public_title": "5 mL Sample", "price": 2599},
            {"id": 4, "public_title": "75 ml Retail Bottle", "price": 25999},
        ]
        def offer(variant_id, price, status="InStock"):
            return {"url": f"{url}?variant={variant_id}", "price": price, "priceCurrency": "USD",
                    "availability": f"https://schema.org/{status}"}

        meta = {"product": {"vendor": "Creed", "handle": "creed-aventus", "variants": variants}}
        schema = {"@type": "Product", "name": "Creed Aventus EDP",
                  "offers": [offer(1, 349.99), offer(2, 229.99, "OutOfStock"), offer(3, 25.99), offer(4, 199.99)]}
        html = f'<script>var meta = {json.dumps(meta)};</script><script type="application/ld+json">{json.dumps(schema)}</script>'
        cfg = next(store for store in c.PUBLIC_STORES if store["name"] == "Venba Fragrance")
        bottles, decants = [], []
        c.ingest_public_shopify_product(html, url, cfg, bottles, decants)
        self.assertEqual([(b["size_ml"], b["offer"]["price"], b["offer"]["url"]) for b in bottles],
                         [(100, 349.99, f"{url}?variant=1")])
        self.assertEqual([(d["option"]["ml"], d["option"]["price"]) for d in decants], [(5, 25.99)])
        self.assertIn("Venba Fragrance:2", c.OBSERVED_SOURCE_KEYS)

    def test_nose_paris_separates_bottle_and_sample_offers(self):
        url = "https://noseparis.com/en/stella-mare"
        offers = [
            {"sku": "P-16257-EDP-75ml", "price": "165.00", "availability": "https://schema.org/InStock"},
            {"sku": "S-16257-EDP-1.5ml", "price": "5.00", "availability": "https://schema.org/InStock"},
            {"sku": "P-16257-EDP-100ml", "price": "190.00", "availability": "https://schema.org/OutOfStock"},
        ]
        schema = {"@type": "Product", "name": "Stella Mare", "brand": "Bienaimé",
                  "offers": [{**offer, "priceCurrency": "EUR"} for offer in offers]}
        config = {
            "sku": {"13084": offers[0]["sku"], "13085": offers[1]["sku"]},
            "attributes": {"146": {"code": "attribute_size", "options": [
                {"id": "5799", "products": ["13084"]}, {"id": "5599", "products": ["13085"]},
            ]}},
        }
        html = (f'<script type="application/ld+json">{json.dumps(schema)}</script>'
                f'<script type="application/json">{json.dumps(config)}</script>')
        bottles, decants = [], []
        self.assertTrue(c.nose_paris_product(html, url, 1.1, bottles, decants))
        self.assertEqual([(b["size_ml"], b["offer"]["price"], b["offer"]["url"]) for b in bottles],
                         [(75, 181.50, f"{url}?attribute_size=5799")])
        self.assertEqual([(d["option"]["ml"], d["option"]["price"], d["option"]["priceEur"],
                           d["option"]["url"]) for d in decants],
                         [(1.5, 5.50, 5.0, f"{url}?attribute_size=5599")])
        self.assertIn("Nose Paris:P-16257-EDP-100ml", c.OBSERVED_SOURCE_KEYS)

    def test_jomashop_keeps_base_and_item_coupon_prices_separate(self):
        item = {
            "sku": "EXAMPLE",
            "stock_status": "IN_STOCK",
            "url_key": "rasasi-hawas-ice",
            "name_wout_brand": "Men's Hawas Ice Eau De Perfume Spray 3.38 oz Fragrances 614514331040",
            "moredetails": {"more_details_text": {"department": "Fragrances", "manufacturer": "Rasasi"}},
            "promotext_data_info": {"promotext_code": "EXTRA10"},
            "price_range": {"minimum_price": {
                "final_price": {"value": 32.99, "currency": "USD"},
                "plp_price": {"has_coupon": 1, "now_price": 22.99},
            }},
        }
        bottles, _ = c.ingest_jomashop_items([item, {**item, "sku": "SOLD-OUT", "stock_status": "OUT_OF_STOCK"}])
        self.assertEqual(len(bottles), 1)
        self.assertEqual(bottles[0]["slug"], "rasasi-hawas-ice-edp")
        self.assertEqual(bottles[0]["size_ml"], 100)
        offer = bottles[0]["offer"]
        self.assertEqual(offer["price"], 32.99)
        self.assertEqual(offer["coupon"], {"code": "EXTRA10", "price": 22.99})
        self.assertIn("click-101227765-17045057?url=", offer["url"])
        item["promotext_data_info"]["promotext_platform"] = "app"
        self.assertNotIn("coupon", c.ingest_jomashop_items([item])[0][0]["offer"])

    def test_rejects_hair_care_without_blocking_perfume_houses(self):
        self.assertTrue(c.unsupported_format("T-Lab Coco Therapy Duo Mask 300ml Hair Care"))
        self.assertTrue(c.unsupported_format("Deep Conditioning Hair-Masque"))
        self.assertFalse(c.unsupported_format("Masque Milano Mandala Eau de Parfum"))

    def test_sensa_aventus_for_her_resolves_to_creed(self):
        title = "Aventus EDP For Women"
        house = c.resolve_house("Sensa Beauty", title)
        self.assertEqual(house, "Creed")
        self.assertEqual(c.normalize_title(title, house, "Sensa Beauty")[1], "creed-aventus-for-her")
        self.assertEqual(c.identity("Sensa Beauty", "Aventus For Her EDP"),
                         ("Creed", "Aventus For Her", "creed-aventus-for-her"))

    def test_creed_aventus_variants_keep_distinct_canonical_ids(self):
        cases = {
            "Creed Aventus EDP Men": "creed-aventus",
            "Creed Aventus Official Sample": "creed-aventus",
            "Creed Absolu Aventus EDP Men": "creed-absolu-aventus",
            "Creed Aventus Cologne EDP Men": "creed-aventus-cologne",
            "Creed Aventus For Her Eau De Parfum": "creed-aventus-for-her",
            "Aventus / Creed EDP Spray 1.0 oz (30 ml) (w)": "creed-aventus-for-her",
            "Creed Aventus Cologne Extrait": "creed-aventus-cologne-extrait",
        }
        for title, expected in cases.items():
            with self.subTest(title=title):
                self.assertEqual(c.normalize_title(title, "Creed", "Creed")[1], expected)

    def test_reviewed_catalog_aliases_keep_different_releases_separate(self):
        self.assertEqual(c.resolve_house("Mont Blanc"), "Montblanc")
        self.assertEqual(c.resolve_house("YvesSaintLaurent"), "Yves Saint Laurent")
        self.assertEqual(c.identity("Mont Blanc", "Explorer EDP"), c.identity("Montblanc", "Explorer EDP"))
        self.assertEqual(c.identity("Parfums de Marly", "Pegasus EDP Men"), c.identity("Parfums de Marly", "Pegasus EDP"))
        self.assertNotEqual(c.identity("Parfums de Marly", "Pegasus Exclusif EDP")[2],
                            c.identity("Parfums de Marly", "Pegasus EDP")[2])
        self.assertNotEqual(c.identity("Burberry", "Her EDP")[2],
                            c.identity("Burberry", "Her EDP Intense For Her")[2])

    def test_beautyliv_checks_stock_and_usd_per_size(self):
        cfg = next(store for store in c.PUBLIC_STORES if store["name"] == "BeautyLIV")
        url = "https://www.beautyliv.com/product/azzaro-most-wanted"
        html = """
        <meta property="og:type" content="product">
        <meta property="product:price:currency" content="USD">
        <span class="size-btn active" data-product-id="100" data-product-link="azzaro-most-wanted"
              data-size="3.3 oz" data-stock="2" data-price="165.00"></span>
        <span class="size-btn" data-product-id="101" data-product-link="azzaro-most-wanted"
              data-size="1.7 oz" data-stock="0" data-price="102.00"></span>
        <script type="application/json">
        [{"item_id":"100","item_name":"The Most Wanted Parfum","item_brand":"Azzaro","item_category":"FRAGRANCE"}]
        </script>
        """
        bottles, decants = [], []
        c.ingest_beautyliv_product(html, url, cfg, bottles, decants)
        self.assertEqual([(item["size_ml"], item["offer"]["price"], item["offer"]["url"]) for item in bottles],
                         [(100, 165.0, url)])
        self.assertFalse(decants)

    def test_retailer_suffix_aliases_keep_gendered_editions_separate(self):
        self.assertEqual(c.identity("Dior", "Eau Sauvage EDT m"), c.identity("Dior", "Eau Sauvage EDT"))
        self.assertEqual(c.identity("Montblanc", "Legend Spirit EDT m"), c.identity("Montblanc", "Legend Spirit EDT"))
        self.assertNotEqual(c.identity("Gucci", "Guilty Absolute EDP m")[2],
                            c.identity("Gucci", "Guilty Absolute EDP w")[2])

    def test_quarantine_history(self):
        key = "xerjoff-erba-pura:100_retail"
        good = "xerjoff-erba-pura:100_tester"
        old = {"low":16.99,"high":149.99,"avg":102.3,"samples":5}
        h = {key:old.copy(),good:{"low":135,"avg":140,"high":149,"samples":4}}
        c.quarantine_contaminated_history(h)
        self.assertNotIn(key,h)
        self.assertEqual(h["quarantine:deodorant-v52:"+key],old)
        self.assertIn(good,h)
        h[key] = {"low":149.99,"avg":149.99,"high":149.99,"samples":1}
        c.quarantine_contaminated_history(h)
        self.assertEqual(h[key]["low"],149.99)

if __name__ == "__main__":
    unittest.main()
