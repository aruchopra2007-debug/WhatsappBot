# 🛒 WhatsApp Grocery Price Comparison Bot

A real-time bot that compares grocery prices across **Blinkit** and **Zepto** — delivered directly to your WhatsApp.

```
User: "Mushroom, Ginger, Paneer 100gm, Tomato 1kg"

Bot:  🛒 Grocery Price Comparison — Blinkit vs Zepto

      1. *Mushroom*
         🟡 Blinkit: ₹45  |  🟣 Zepto: ₹52
         → 🟡 *Blinkit wins!* (saves ₹7)

      2. *Paneer* _100g_
         🟡 Blinkit: ₹89  |  🟣 Zepto: ₹85
         → 🟣 *Zepto wins!* (saves ₹4)
      ...
      💰 Combined best = ₹218
```

---

## Architecture

```
WhatsApp ──► Twilio ──► Flask /webhook
                              │
                    ┌─────────┴──────────┐
                    │  OpenAI gpt-4o-mini │  ← parse grocery list
                    └─────────┬──────────┘
                              │ structured items
                    ┌─────────┴──────────┐
                    │  Playwright scraper │  ← parallel tabs
                    │  Blinkit  │  Zepto  │
                    └─────────┬──────────┘
                              │ prices
                    ┌─────────┴──────────┐
                    │  Formatter + Twilio │  ← send reply
                    └────────────────────┘
```

---

## Quick Start

### 1. Clone / download and install dependencies

```bash
cd grocery-bot
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium      # downloads headless browser
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in your keys in .env
```

| Variable | Where to get it |
|---|---|
| `TWILIO_ACCOUNT_SID` | [console.twilio.com](https://console.twilio.com) → Account Info |
| `TWILIO_AUTH_TOKEN` | Same page |
| `TWILIO_WHATSAPP_FROM` | Messaging → Try WhatsApp (Sandbox number, default `+14155238886`) |
| `OPENAI_API_KEY` | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |

### 3. Test locally (no WhatsApp needed)

```bash
python test_bot.py "Mushroom, Paneer 100g, Tomato 1kg"
```

This runs the full OpenAI + Playwright pipeline and prints results to your terminal.

### 4. Start Flask server

```bash
python app.py
# Server running on http://0.0.0.0:5000
```

### 5. Expose with ngrok

```bash
# Install ngrok: https://ngrok.com/download
ngrok http 5000
# Copy the https URL, e.g.: https://abc123.ngrok-free.app
```

### 6. Configure Twilio WhatsApp Sandbox

1. Go to [Twilio Console → Messaging → Try WhatsApp](https://console.twilio.com/us1/develop/sms/try-it-out/whatsapp-learn)
2. Join sandbox: WhatsApp `+14155238886`, send code shown on screen
3. Under **Sandbox Settings**, set:
   - **When a message comes in** → `https://abc123.ngrok-free.app/webhook`
   - Method: `HTTP POST`
4. Save

### 7. Send a message!

WhatsApp the sandbox number:
```
Mushroom, Ginger, Paneer 100gm, Tomato 1kg, Curd 500g
```

---

## File Structure

```
grocery-bot/
├── app.py           # Flask webhook server (Twilio integration)
├── parser.py        # OpenAI grocery list parser
├── scraper.py       # Playwright scraper for Blinkit + Zepto
├── formatter.py     # WhatsApp message formatter
├── test_bot.py      # Local CLI test (no Twilio needed)
├── requirements.txt
└── .env.example
```

---

## How It Works

### 1. `app.py` — Flask Webhook
- Receives `POST /webhook` from Twilio
- Immediately replies "searching..." so Twilio doesn't time out
- Spawns a background thread for scraping
- Sends the final result via Twilio REST API

### 2. `parser.py` — OpenAI Parsing
- Sends raw user text to `gpt-4o-mini` with a structured prompt
- Returns `[{"name": "Paneer", "quantity": "100g"}, ...]`
- Falls back to comma-split if OpenAI is unavailable

### 3. `scraper.py` — Playwright Scraping
- Launches one headless Chromium browser
- Opens parallel tabs for Blinkit and Zepto per item
- Capped at 4 concurrent tabs (configurable via `MAX_CONCURRENT`)
- Extracts price + unit from product cards using CSS selectors
- Falls back to regex price extraction if selectors change

### 4. `formatter.py` — WhatsApp Formatting
- Builds a WhatsApp-compatible message using `*bold*` and `_italic_`
- Shows per-item winner + savings
- Footer shows combined optimal spend

---

## Scraper Notes

Both Blinkit and Zepto are JavaScript SPAs. The scraper:
- Uses `domcontentloaded` + explicit `wait_for_selector` for reliability
- Sends realistic browser headers and Indian locale to avoid bot detection
- Uses fallback selectors in case the primary ones change

**If prices show `—`:** The site's HTML structure may have changed. Inspect the page and update selectors in `scraper.py`. The key selectors are:

| Platform | Price selector | Unit selector |
|---|---|---|
| Blinkit | `[data-test-id="product-price"]` | `[data-test-id="product-weight"]` |
| Zepto | `[data-testid="product-price"]` | `[data-testid="product-quantity"]` |

---

## Production Considerations

- **Location**: Blinkit/Zepto show different prices by delivery pincode. Consider adding a pincode to the search URL or using a VPN/proxy in your target city.
- **Rate limiting**: Add `asyncio.sleep(1)` between items if you get blocked.
- **Caching**: Cache prices for 15 minutes to reduce scraping load.
- **Twilio timeout**: Twilio waits only 15s for a webhook reply — the bot uses a background thread to avoid this.
- **Deploy**: Railway, Render, or a ₹500/mo VPS all work. Just run `python app.py` and point your public URL to Twilio.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `playwright install` fails | Run as admin or try `playwright install --with-deps chromium` |
| Prices are `—` | Site selectors changed — inspect element on blinkit.com and update `scraper.py` |
| Twilio not calling webhook | Check ngrok is running and URL is saved in Twilio sandbox settings |
| OpenAI returns bad JSON | `parser.py` strips markdown fences; check `OPENAI_API_KEY` is set |
| Bot doesn't reply | Check Flask logs (`python app.py` output) for errors in the background thread |
