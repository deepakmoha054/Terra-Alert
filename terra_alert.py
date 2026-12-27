#!/usr/bin/env python3
"""Telegram alert for DWC Terra sales. Only notifies; it never orders.

Run:  python3 terra_alert.py --test
      python3 terra_alert.py
"""
import getpass, json, os, random, sys, time, urllib.parse, urllib.request

SHOP = "https://delhiwatchcompany.com"
PAGE = SHOP + "/products/dwc-terra"
FEED = SHOP + "/products.json?limit=250&page={}"   # standard Shopify product list
CLOSED_TEXT = "pre-orders are now closed"
EVERY = 120   # seconds between checks
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "terra_state.json")

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "terra-alert (personal)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")

def send(text):
    data = urllib.parse.urlencode({"chat_id": os.environ["TG_CHAT"], "text": text}).encode()
    url = f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}/sendMessage"
    urllib.request.urlopen(url, data, timeout=20).read()

def setup():
    """Ask for the token and look up the chat ID if they are not set."""
    if not os.environ.get("TG_TOKEN"):
        os.environ["TG_TOKEN"] = getpass.getpass("Bot token (hidden while typing): ").strip()
    if not os.environ.get("TG_CHAT"):
        url = f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}/getUpdates"
        chats = [u["message"]["chat"]["id"] for u in json.loads(fetch(url))["result"]
                 if "message" in u and u["message"]["chat"]["type"] == "private"]
        if not chats:
            sys.exit("Send your bot a message in Telegram, then run this again.")
        os.environ["TG_CHAT"] = str(chats[-1])
        print("Chat ID:", chats[-1])

def snapshot():
    """Every Terra listing and variant, plus whether the closed notice is showing."""
    state = {}
    for page in range(1, 6):
        products = json.loads(fetch(FEED.format(page)))["products"]
        if not products:
            break
        for p in products:
            if "terra" in p["title"].lower():
                for v in p["variants"]:
                    key = f"{p['title']} / {v['title']} | {SHOP}/products/{p['handle']}"
                    state[key] = bool(v.get("available"))
    state["closed notice | " + PAGE] = CLOSED_TEXT in fetch(PAGE).lower()
    return state

def changes(old, new):
    out = []
    for key, value in new.items():
        if key.startswith("closed notice"):
            if old.get(key) and not value:
                out.append("Closed notice is gone: " + key.split("| ")[1])
        elif key not in old:
            out.append(("NEW, available: " if value else "NEW, not yet available: ") + key)
        elif value and not old[key]:
            out.append("NOW AVAILABLE: " + key)
    return out

def main():
    setup()
    if "--test" in sys.argv:
        send("Terra alert test: Telegram works.")
        now = snapshot()
        print(json.dumps(now, indent=2))
        return
    try:
        with open(STATE) as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = None
    if "--once" in sys.argv:   # one check, then exit (for GitHub Actions)
        new = snapshot()
        if old is None:
            send("Terra watcher started on GitHub.\n" +
                 "\n".join(f"{k}: {v}" for k, v in new.items()))
        elif changes(old, new):
            send("DWC TERRA ALERT\n" + "\n".join(changes(old, new)))
        with open(STATE, "w") as f:
            json.dump(new, f, indent=1)
        return
    fails = 0
    while True:
        try:
            new = snapshot()
            if old is None:
                send("Terra watcher started. Current state:\n" +
                     "\n".join(f"{k}: {v}" for k, v in new.items()))
            else:
                found = changes(old, new)
                if found:
                    send("DWC TERRA ALERT\n" + "\n".join(found))
            old = new
            with open(STATE, "w") as f:
                json.dump(new, f)
            fails = 0
        except Exception as e:
            fails += 1
            print("check failed:", type(e).__name__, getattr(e, "code", ""))
            if fails == 10:
                try:
                    send("Terra watcher: 10 checks failed in a row. Please look at it.")
                except Exception:
                    pass
        time.sleep(EVERY * min(fails + 1, 5) + random.uniform(0, 15))

if __name__ == "__main__":
    main()
