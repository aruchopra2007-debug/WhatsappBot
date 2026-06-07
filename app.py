"""
WhatsApp Grocery Price Comparison Bot
Stack: Flask + Twilio + OpenAI + Playwright
"""

import os
import asyncio
import logging
from flask import Flask, request, Response
from twilio.twiml.messaging_response import MessagingResponse
from twilio.rest import Client
from dotenv import load_dotenv

from parser import parse_grocery_list
from scraper import scrape_all_prices
from formatter import format_comparison_message

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__)

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN  = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")

twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)


def send_whatsapp(to: str, body: str):
    """Send a WhatsApp message via Twilio REST API (used for async delayed replies)."""
    twilio_client.messages.create(
        from_=TWILIO_WHATSAPP_FROM,
        to=to,
        body=body,
    )


@app.route("/webhook", methods=["POST"])
def webhook():
    """Twilio webhook endpoint — receives incoming WhatsApp messages."""
    incoming_msg = request.form.get("Body", "").strip()
    sender       = request.form.get("From", "")

    logger.info(f"Received from {sender}: {incoming_msg}")

    # Immediately acknowledge Twilio so it doesn't retry
    ack = MessagingResponse()
    ack.message("🛒 Got your list! Searching Blinkit & Zepto... give me ~30 seconds ⏳")

    # Kick off async scraping in background (after response is sent)
    import threading
    threading.Thread(
        target=_process_and_reply,
        args=(incoming_msg, sender),
        daemon=True,
    ).start()

    return Response(str(ack), mimetype="text/xml")


def _process_and_reply(raw_text: str, sender: str):
    """Parse → scrape → format → send reply. Runs in a background thread."""
    try:
        # Step 1 — parse grocery list with OpenAI
        items = parse_grocery_list(raw_text)
        logger.info(f"Parsed items: {items}")

        if not items:
            send_whatsapp(sender, "❌ Couldn't parse any grocery items. Try: 'Mushroom, Paneer 100g, Tomato 1kg'")
            return

        send_whatsapp(sender, f"✅ Found {len(items)} item(s): {', '.join(i['name'] for i in items)}\n🔍 Fetching live prices...")

        # Step 2 — scrape prices (async, both platforms in parallel)
        results = asyncio.run(scrape_all_prices(items))

        # Step 3 — format and send final comparison
        message = format_comparison_message(results)
        send_whatsapp(sender, message)

    except Exception as e:
        logger.error(f"Processing error: {e}", exc_info=True)
        send_whatsapp(sender, "⚠️ Something went wrong while fetching prices. Please try again.")


@app.route("/health", methods=["GET"])
def health():
    return {"status": "ok", "bot": "grocery-price-comparison"}, 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    logger.info(f"Starting bot on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False)
