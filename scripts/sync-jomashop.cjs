const { chromium } = require('playwright');
const { writeFileSync, renameSync } = require('node:fs');

const gtin = '3508440004352';
const productUrl = 'https://www.jomashop.com/creed-mens-absolu-aventus-edp-spray-3-4-oz-fragrances-3508440004352.html';

async function observePrice() {
  const executablePath = process.env.JOMASHOP_CHROMIUM;
  const browser = await chromium.launch({ executablePath });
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
        if (offer.availability === 'https://schema.org/OutOfStock') return { price: null };
        if (offer.availability !== 'https://schema.org/InStock') continue;
        const asking = document.body.innerText.match(/\bAsking\s*\$\s*([\d,]+\.\d{2})/);
        if (!asking) continue;
        const price = Number(asking[1].replaceAll(',', ''));
        if (Number.isFinite(price) && price > 0) return { price };
      }
      return null;
    }, { gtin, productUrl }, { timeout: 16000 });
    return (await observed.jsonValue()).price;
  } finally {
    await browser.close();
  }
}

observePrice().then(price => {
  const output = { updatedAt: new Date().toISOString(), price };
  writeFileSync('jomashop-creed.json.tmp', JSON.stringify(output) + '\n');
  renameSync('jomashop-creed.json.tmp', 'jomashop-creed.json');
  console.log('Jomashop Creed Absolu Aventus 100 mL:', price === null ? 'out of stock' : `$${price.toFixed(2)} USD`);
}).catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
