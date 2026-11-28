import json
import os
import re
import requests
from playwright.sync_api import sync_playwright

URL = "https://waltonbd.com/csm-status"
SR_NUMBER = os.environ.get("SR_NUMBER", "26112604274")
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
STATE_FILE = "status_state.json"


def send_telegram(message: str):
    if not BOT_TOKEN or not CHAT_ID:
        raise ValueError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID")
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    resp = requests.post(
        api_url,
        json={
            "chat_id": CHAT_ID,
            "text": message,
            "parse_mode": "HTML",
        },
        timeout=20,
    )
    resp.raise_for_status()


def fetch_walton_status(sr_no: str) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 412, "height": 915})
        page.goto(URL, wait_until="networkidle", timeout=60000)

        # কোনো পপআপ বা ব্যানার থাকলে বন্ধ করার চেষ্টা
        for selector in [
            "button:has-text('×')",
            "button:has-text('X')",
            ".close",
            "[aria-label='Close']",
        ]:
            try:
                loc = page.locator(selector).first
                if loc.is_visible(timeout=1500):
                    loc.click()
            except Exception:
                pass

        # SR No ইনপুট ফিল্ড খুঁজে ভ্যালু বসানো ও Submit করা
        input_box = page.locator("input[type='text'], input[type='number'], input").first
        input_box.fill(sr_no)

        submit_btn = page.locator(
            "button[type='submit'], input[type='submit'], button:has-text('Submit')"
        ).first
        submit_btn.click()

        page.wait_for_timeout(4000)
        text = page.inner_text("body")
        browser.close()

    job_status_match = re.search(r"JOB STATUS:\s*([A-Z0-9 _-]+)", text, re.IGNORECASE)
    service_center_match = re.search(r"Service Center Name:\s*(.+)", text)
    model_match = re.search(r"Model Name:\s*(.+)", text)

    job_status = job_status_match.group(1).strip() if job_status_match else None
    service_center = (
        service_center_match.group(1).strip() if service_center_match else "CSM, Maulvibazar"
    )
    model_name = model_match.group(1).strip() if model_match else "WFB-2E0-GDXX-XX"

    if not job_status:
        raise RuntimeError("Could not parse JOB STATUS from page response.")

    return {
        "sr_no": sr_no,
        "job_status": job_status,
        "service_center": service_center,
        "model_name": model_name,
    }


def main():
    current = fetch_walton_status(SR_NUMBER)

    previous = {}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            previous = json.load(f)

    old_status = previous.get("job_status")
    new_status = current["job_status"]

    if old_status != new_status:
        msg = (
            "🔔 <b>Walton সার্ভিস স্ট্যাটাস আপডেট!</b>\n\n"
            f"<b>SR No:</b> <code>{current['sr_no']}</code>\n"
            f"<b>Model:</b> {current['model_name']}\n"
            f"<b>Service Center:</b> {current['service_center']}\n"
            f"<b>আগের অবস্থা:</b> {old_status or 'প্রথম চেক'}\n"
            f"<b>বর্তমান অবস্থা:</b> <b>{new_status}</b>"
        )
        send_telegram(msg)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2, ensure_ascii=False)
        print(f"Status changed ({old_status} -> {new_status}). Telegram alert sent.")
    else:
        print(f"No change. Status remains: {new_status}")


if __name__ == "__main__":
    main()
