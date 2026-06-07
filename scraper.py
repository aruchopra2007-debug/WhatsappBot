"""
scraper.py — Playwright-based real-time price scraper for Blinkit and Zepto.

Scrapes both platforms in parallel for each grocery item.
Returns a structured dict of results per item.
"""

import asyncio
import logging
import re
from playwright.async_api import async_playwright, Page, BrowserContext

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# Config
# ──────────────────────────────────────────────
BLINKIT_SEARCH  = "https://blinkit.com/s/?q={query}"
ZEPTO_SEARCH    = "https://www.zepto.app/search?query={query}"

TIMEOUT = 15_000   # ms per page load
MAX_CONCURRENT = 4  # parallel browser tabs

HEADERS = {
    "user-agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "accept-language": "en-IN,en;q=0.9",
}


# ──────────────────────────────────────────────
# Price helpers
# ──────────────────────────────────────────────
def _parse_price(text: str) -> float | None:
    """Extract numeric price from strings like '₹45', 'Rs. 89.5', '120'."""
    if not text:
        return None
    match = re.search(r"[\d,]+\.?\d*", text.replace(",", ""))
    if match:
        try:
            return float(match.group().replace(",", ""))
        except ValueError:
            pass
    return None


# ──────────────────────────────────────────────
# Blinkit scraper
# ──────────────────────────────────────────────
async def scrape_blinkit(page: Page, item: dict) -> dict:
    """Scrape the first product result from Blinkit for a given item."""
    query = item["name"]
    if item.get("quantity"):
        query += f" {item['quantity']}"

    url = BLINKIT_SEARCH.format(query=query.replace(" ", "+"))
    result = {"platform": "Blinkit", "item": item["name"], "price": None, "unit": None, "url": url, "error": None}

    try:
        await page.goto(url, timeout=TIMEOUT, wait_until="domcontentloaded")

        # Wait for product cards
        await page.wait_for_selector('[data-test-id="plp-product"]', timeout=TIMEOUT)

        # Grab first product card
        card = page.locator('[data-test-id="plp-product"]').first

        # Product name / weight
        try:
            unit_el = card.locator('[data-test-id="product-weight"]')
            result["unit"] = (await unit_el.inner_text(timeout=3000)).strip()
        except Exception:
            pass

        # Price
        try:
            price_el = card.locator('[data-test-id="product-price"]')
            price_text = (await price_el.inner_text(timeout=3000)).strip()
            result["price"] = _parse_price(price_text)
            result["price_text"] = price_text
        except Exception:
            # Alternative selector fallback
            try:
                price_el = card.locator(".Product__UpdatedPrice-sc-11dk8zk-4").first
                price_text = (await price_el.inner_text(timeout=3000)).strip()
                result["price"] = _parse_price(price_text)
                result["price_text"] = price_text
            except Exception as e2:
                result["error"] = f"price not found: {e2}"

        logger.info(f"Blinkit {item['name']}: {result.get('price_text','N/A')} ({result.get('unit','')})")

    except Exception as e:
        result["error"] = str(e)
        logger.warning(f"Blinkit scrape failed for {item['name']}: {e}")

    return result


# ──────────────────────────────────────────────
# Zepto scraper
# ──────────────────────────────────────────────
async def scrape_zepto(page: Page, item: dict) -> dict:
    """Scrape the first product result from Zepto for a given item."""
    query = item["name"]
    if item.get("quantity"):
        query += f" {item['quantity']}"

    url = ZEPTO_SEARCH.format(query=query.replace(" ", "%20"))
    result = {"platform": "Zepto", "item": item["name"], "price": None, "unit": None, "url": url, "error": None}

    try:
        await page.goto(url, timeout=TIMEOUT, wait_until="domcontentloaded")

        # Zepto is React SPA — wait for product grid
        await page.wait_for_selector('[data-testid="product-card"]', timeout=TIMEOUT)

        card = page.locator('[data-testid="product-card"]').first

        # Unit / weight
        try:
            unit_el = card.locator('[data-testid="product-quantity"]')
            result["unit"] = (await unit_el.inner_text(timeout=3000)).strip()
        except Exception:
            pass

        # Price
        try:
            price_el = card.locator('[data-testid="product-price"]')
            price_text = (await price_el.inner_text(timeout=3000)).strip()
            result["price"] = _parse_price(price_text)
            result["price_text"] = price_text
        except Exception:
            # Fallback: look for any rupee symbol in the card
            try:
                full_text = await card.inner_text(timeout=3000)
                price_match = re.search(r"₹\s*(\d+\.?\d*)", full_text)
                if price_match:
                    result["price"] = float(price_match.group(1))
                    result["price_text"] = price_match.group(0)
            except Exception as e2:
                result["error"] = f"price not found: {e2}"

        logger.info(f"Zepto {item['name']}: {result.get('price_text','N/A')} ({result.get('unit','')})")

    except Exception as e:
        result["error"] = str(e)
        logger.warning(f"Zepto scrape failed for {item['name']}: {e}")

    return result


# ──────────────────────────────────────────────
# Orchestrator — scrape all items on both platforms
# ──────────────────────────────────────────────
async def scrape_all_prices(items: list[dict]) -> list[dict]:
    """
    Scrape Blinkit and Zepto for every item in parallel.
    Returns list of comparison dicts:
      {item, blinkit: {...}, zepto: {...}, winner: "Blinkit"|"Zepto"|"tie"|"unavailable"}
    """
    results = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
            ],
        )

        # Shared browser context (one set of cookies/headers)
        context: BrowserContext = await browser.new_context(
            extra_http_headers=HEADERS,
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            viewport={"width": 1280, "height": 800},
        )

        # Semaphore to cap concurrent tabs
        sem = asyncio.Semaphore(MAX_CONCURRENT)

        async def fetch_item(item: dict) -> dict:
            async with sem:
                blinkit_page = await context.new_page()
                zepto_page   = await context.new_page()
                try:
                    blinkit_result, zepto_result = await asyncio.gather(
                        scrape_blinkit(blinkit_page, item),
                        scrape_zepto(zepto_page, item),
                    )
                finally:
                    await blinkit_page.close()
                    await zepto_page.close()

                return _compare(item, blinkit_result, zepto_result)

        tasks = [fetch_item(item) for item in items]
        results = await asyncio.gather(*tasks)

        await context.close()
        await browser.close()

    return list(results)


def _compare(item: dict, blinkit: dict, zepto: dict) -> dict:
    """Determine which platform offers the better deal."""
    bp = blinkit.get("price")
    zp = zepto.get("price")

    if bp is not None and zp is not None:
        if bp < zp:
            winner = "Blinkit"
        elif zp < bp:
            winner = "Zepto"
        else:
            winner = "tie"
    elif bp is not None:
        winner = "Blinkit"
    elif zp is not None:
        winner = "Zepto"
    else:
        winner = "unavailable"

    return {
        "item": item["name"],
        "quantity_requested": item.get("quantity"),
        "blinkit": blinkit,
        "zepto": zepto,
        "winner": winner,
    }
