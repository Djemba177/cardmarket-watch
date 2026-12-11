
import json
import os
import re
import sys
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

USD_TO_EUR = float(os.environ.get("USD_TO_EUR") or "0.86")

WATCHES = [
    {
        "name": "30th Celebration JP Booster Box",
        "url": "https://www.cardmarket.com/en/Pokemon/Products/Booster-Boxes/30th-Celebration-JP-Booster-Box?language=7",
        "max_usd": 110,
    },
    {
        "name": "Inferno X Booster Box",
        "url": "https://www.cardmarket.com/en/Pokemon/Products/Booster-Boxes/Inferno-X-Booster-Box?language=7",
        "max_usd": 62,
    },
    {
        "name": "The Glory of Team Rocket Booster Box",
        "url": "https://www.cardmarket.com/en/Pokemon/Products/Booster-Boxes/The-Glory-of-Team-Rocket-Booster-Box?language=7",
        "max_usd": 90,
    },
]

NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "")
STATE_FILE = Path(__file__).with_name("state.json")


def parse_price(text):
    m = re.search(r"(\d[\d.]*),(\d{2})", text)
    if not m:
        return None
    return float(m.group(1).replace(".", "") + "." + m.group(2))


def get_lowest(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    try:
        page.wait_for_selector(".article-row", timeout=30000)
    except Exception:
        return None, None
    row = page.query_selector(".article-row")
    price_el = row.query_selector(".price-container") or row
    price = parse_price(price_el.inner_text())
    seller_el = row.query_selector(".seller-name")
    seller = seller_el.inner_text().strip() if seller_el else "?"
    return price, seller


def notify(title, message, url):
    if not NTFY_TOPIC:
        print("NTFY_TOPIC saknas:", title, message)
        return
    requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={"Title": title.encode("utf-8"), "Click": url, "Priority": "high"},
        timeout=15,
    )


def main():
    print("Startar bevakning, kurs USD->EUR:", USD_TO_EUR)
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="en-GB",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
        )
        page = ctx.new_page()

        for w in WATCHES:
            limit_eur = w["max_usd"] * USD_TO_EUR
            price, seller = get_lowest(page, w["url"])
            if price is None:
                print(f"[{w['name']}] kunde inte lasa pris (Cloudflare/andrad sida?)")
                continue

            print(f"[{w['name']}] lagsta {price:.2f} EUR (grans {limit_eur:.2f} EUR)")
            last = state.get(w["name"])

            if price <= limit_eur:
                if last is None or price < last:
                    notify(
                        f"{w['name']}: {price:.2f} EUR",
                        f"Saljare: {seller}. Din grans: ${w['max_usd']}.",
                        w["url"],
                    )
                    state[w["name"]] = price
            else:
                state.pop(w["name"], None)

        browser.close()

    STATE_FILE.write_text(json.dumps(state, indent=2))
    print("Klar.")


if __name__ == "__main__":
    sys.exit(main())
