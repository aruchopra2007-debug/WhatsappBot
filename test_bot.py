"""
test_bot.py — Test the full pipeline locally without Twilio/WhatsApp.
Usage: python test_bot.py "Mushroom, Ginger, Paneer 100gm, Tomato 1kg"
"""
import sys
import asyncio
from dotenv import load_dotenv

load_dotenv()

from parser import parse_grocery_list
from scraper import scrape_all_prices
from formatter import format_comparison_message


def main():
    raw = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "Mushroom, Paneer 100g, Tomato 1kg, Ginger"
    print(f"\n📝 Input: {raw!r}\n")

    print("🔍 Parsing with OpenAI...")
    items = parse_grocery_list(raw)
    for it in items:
        print(f"  • {it['name']}" + (f" ({it['quantity']})" if it.get("quantity") else ""))

    print(f"\n🌐 Scraping {len(items)} item(s) across Blinkit + Zepto...\n")
    results = asyncio.run(scrape_all_prices(items))

    print("\n" + "═" * 60)
    print(format_comparison_message(results))
    print("═" * 60)


if __name__ == "__main__":
    main()
