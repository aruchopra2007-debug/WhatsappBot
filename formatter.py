"""
formatter.py — Formats scraper results into a clean WhatsApp message.
WhatsApp supports basic formatting: *bold*, _italic_, ~strikethrough~
"""

PLATFORM_EMOJI = {
    "Blinkit": "🟡",
    "Zepto":   "🟣",
    "tie":     "🤝",
    "unavailable": "❌",
}

WINNER_LABEL = {
    "Blinkit":     "🟡 *Blinkit wins!*",
    "Zepto":       "🟣 *Zepto wins!*",
    "tie":         "🤝 *Same price on both!*",
    "unavailable": "❌ *Not found on either*",
}


def _fmt_price(result: dict) -> str:
    p = result.get("price")
    u = result.get("unit", "")
    e = result.get("error")

    if p is not None:
        unit_str = f" ({u})" if u else ""
        return f"₹{p:.0f}{unit_str}"
    if e:
        return "—"
    return "—"


def format_comparison_message(results: list[dict]) -> str:
    """
    Build a WhatsApp-friendly comparison message.
    Example output (WhatsApp renders *bold*, _italic_):

    🛒 *Price Comparison — Blinkit vs Zepto*

    1. *Paneer 100g*
       🟡 Blinkit: ₹45  |  🟣 Zepto: ₹52
       → 🟡 *Blinkit wins!* (saves ₹7)

    2. *Tomato 1kg*
       🟡 Blinkit: —  |  🟣 Zepto: ₹35
       → 🟣 *Zepto wins!*
    ...
    💰 Total if you buy everything on cheapest platforms:
       Blinkit: ₹45 (1 item)  |  Zepto: ₹87 (2 items)
    """
    lines = ["🛒 *Grocery Price Comparison — Blinkit vs Zepto*\n"]

    total_blinkit = 0.0
    total_zepto   = 0.0
    blinkit_count = 0
    zepto_count   = 0

    for i, res in enumerate(results, 1):
        item     = res["item"]
        qty      = res.get("quantity_requested")
        winner   = res["winner"]
        blinkit  = res["blinkit"]
        zepto    = res["zepto"]

        bp = blinkit.get("price")
        zp = zepto.get("price")

        header = f"*{item}*" + (f" _{qty}_" if qty else "")
        blinkit_str = f"🟡 Blinkit: {_fmt_price(blinkit)}"
        zepto_str   = f"🟣 Zepto: {_fmt_price(zepto)}"

        # Savings annotation
        savings_str = ""
        if bp is not None and zp is not None and bp != zp:
            saving = abs(bp - zp)
            savings_str = f" (saves ₹{saving:.0f})"

        winner_str  = WINNER_LABEL.get(winner, "")
        arrow_line  = f"  → {winner_str}{savings_str}"

        lines.append(f"{i}. {header}")
        lines.append(f"   {blinkit_str}  |  {zepto_str}")
        lines.append(arrow_line)
        lines.append("")  # blank line between items

        # Accumulate totals
        if winner == "Blinkit" and bp is not None:
            total_blinkit += bp
            blinkit_count += 1
        elif winner == "Zepto" and zp is not None:
            total_zepto += zp
            zepto_count += 1
        elif winner == "tie" and bp is not None:
            total_blinkit += bp
            blinkit_count += 1
        # unavailable → not counted

    # Summary footer
    if blinkit_count + zepto_count > 0:
        lines.append("─────────────────────")
        lines.append("💰 *Best deal summary:*")
        if blinkit_count:
            lines.append(f"   🟡 Blinkit → {blinkit_count} item(s) = ₹{total_blinkit:.0f}")
        if zepto_count:
            lines.append(f"   🟣 Zepto   → {zepto_count} item(s) = ₹{total_zepto:.0f}")
        combined = total_blinkit + total_zepto
        lines.append(f"   🏆 Combined best = ₹{combined:.0f}")
    else:
        lines.append("❌ No prices found. The sites may have changed their layout.")

    lines.append("\n_Prices fetched live. May vary by location/time._")
    return "\n".join(lines)
