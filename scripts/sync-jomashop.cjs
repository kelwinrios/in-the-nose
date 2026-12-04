const { chromium } = require('playwright');
const { writeFileSync, renameSync } = require('node:fs');

const gtin = '3508440004352';
const productUrl = 'https://www.jomashop.com/creed-mens-absolu-aventus-edp-spray-3-4-oz-fragrances-3508440004352.html';

async function observeOffer() {
  const executablePath = process.env.JOMASHOP_CHROMIUM;
  const browser = await chromium.launch(executablePath ? { executablePath } : { channel: "chromium" });
  try {
    const page = await browser.newPage();
    const response = await page.goto(productUrl, { waitUntil: 'domcontentloaded', timeout: 25000 });
    if (!response?.ok() || new URL(page.url()).pathname !== new URL(productUrl).pathname) {
      throw new Error('Jomashop product page unavailable');
    }
    const observed = await page.waitForFunction(({ gtin, productUrl }) => {
      for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
        let product;
        try { product = JSON.parse(script.textContent); } catch { continue; }
        const offer = product.offers;
        if (product['@type'] !== 'Product' || product.gtin13 !== gtin ||
            offer?.url !== productUrl || offer.priceCurrency !== 'USD') continue;
        if (offer.availability === 'https://schema.org/OutOfStock') return { price: null, coupon: null };
        if (offer.availability !== 'https://schema.org/InStock') continue;
        const text = document.body.innerText;
        const asking = text.match(/\bAsking\s*\$\s*([\d,]+\.\d{2})/);
        if (!asking) continue;
        const price = Number(asking[1].replaceAll(',', ''));
        if (!Number.isFinite(price) || price <= 0) continue;
        const promo = text.match(/\b(\d{1,2})% coupon\s+W\/CODE\s+"([A-Z0-9_-]{2,32})"\s+Retail/i);
        const coupon = promo && /after coupon/i.test(text)
          ? { code: promo[2].toUpperCase(), percent: Number(promo[1]) }
          : null;
        return { price, coupon };
      }
      return null;
    }, { gtin, productUrl }, { timeout: 40000 }).catch(async error => {
      const fields = await page.evaluate(() => ({
        title: document.title,
        structuredData: document.querySelectorAll('script[type="application/ld+json"]').length,
        askingPrice: /\bAsking\s*\$/.test(document.body.innerText),
        addToBag: /Add to Bag/i.test(document.body.innerText)
      }));
      console.error("Jomashop product data:", JSON.stringify(fields));
      throw error;
    });
    return await observed.jsonValue();
  } finally {
    await browser.close();
  }
}

observeOffer().then(({ price, coupon }) => {
  const output = { updatedAt: new Date().toISOString(), price, coupon };
  writeFileSync('jomashop-creed.json.tmp', JSON.stringify(output) + '\n');
  renameSync('jomashop-creed.json.tmp', 'jomashop-creed.json');
  console.log('Jomashop Creed Absolu Aventus 100 mL:', price === null ? 'out of stock' : `$${price.toFixed(2)} USD`);
}).catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
