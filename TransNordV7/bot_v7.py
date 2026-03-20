import requests, time, threading, os
from datetime import datetime, timezone
from flask import Flask, jsonify, send_from_directory
from dotenv import load_dotenv

# ---------------- ENV ----------------
load_dotenv()

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK")
FAHRER_LISTE = os.getenv("FAHRER_LISTE", "").split(",")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", 5))
DISCORD_INTERVAL = int(os.getenv("DISCORD_INTERVAL", 3600))
HISTORIC_POINTS = int(os.getenv("HISTORIC_POINTS", 300))
TRUCKERSMP_API = "https://api.truckersmp.com/v2"

driver_state = {}
driver_routes = {}
state_lock = threading.Lock()

# ---------------- HELPERS ----------------
def fetch_player(identifier):
    try:
        resp = requests.get(f"{TRUCKERSMP_API}/player/{identifier}", timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("error") and "response" in data:
            return data["response"]
    except Exception as e:
        print(f"[API] Fehler bei {identifier}: {e}")
    return None

def send_discord(msg):
    try:
        requests.post(DISCORD_WEBHOOK, json={"content": msg}, timeout=10)
    except Exception as e:
        print(f"[Discord] Fehler: {e}")

def build_api_payload():
    with state_lock:
        drivers = []
        for id_, d in driver_state.items():
            drivers.append({
                "id": id_,
                "name": d.get("name"),
                "lat": d.get("lat"),
                "lon": d.get("lon"),
                "online": d.get("online"),
                "speed": d.get("speed", 0),
                "direction": d.get("direction", "-")
            })
        return {"drivers": drivers, "routes": driver_routes}

# ---------------- BOT LOOP ----------------
def bot_loop():
    last_discord = 0
    send_discord("🚀 TransNord V7 Bot gestartet 24/7!")
    while True:
        new_state = {}
        for identifier in FAHRER_LISTE:
            player = fetch_player(identifier)
            if not player:
                with state_lock:
                    if identifier in driver_state:
                        new_state[identifier] = driver_state[identifier]
                continue

            online = bool(player.get("online", False))
            lat = player.get("latitude") or player.get("lat")
            lon = player.get("longitude") or player.get("lon")
            speed = player.get("speed") or 0
            direction = player.get("direction") or "-"

            if lat and lon:
                driver_routes.setdefault(identifier, []).append([lat, lon])
                if len(driver_routes[identifier]) > HISTORIC_POINTS:
                    driver_routes[identifier].pop(0)

            new_state[identifier] = {
                "id": player.get("id"),
                "name": player.get("name", identifier),
                "online": online,
                "lat": lat,
                "lon": lon,
                "speed": speed,
                "direction": direction
            }

        with state_lock:
            driver_state.clear()
            driver_state.update(new_state)

        if time.time() - last_discord > DISCORD_INTERVAL:
            online_count = sum(1 for d in new_state.values() if d["online"])
            total_count = len(new_state)
            send_discord(f"🕒 Status Update: {online_count}/{total_count} Fahrer online")
            last_discord = time.time()

        time.sleep(POLL_INTERVAL)

# ---------------- FLASK ----------------
app = Flask(__name__, static_folder=".", static_url_path="")

@app.route("/api/data")
def api_data():
    return jsonify(build_api_payload())

@app.route("/dashboard")
def dashboard():
    return send_from_directory(".", "dashboard_v7.html")

@app.route("/")
def index():
    return dashboard()

# ---------------- MAIN ----------------
if __name__ == "__main__":
    t = threading.Thread(target=bot_loop, daemon=True)
    t.start()
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port, use_reloader=False)