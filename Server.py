#!/usr/bin/env python3
import time, threading, json, os
from datetime import datetime, timedelta, timezone
from flask import Flask, jsonify, send_from_directory
import requests
requests.packages.urllib3.disable_warnings()
app = Flask(__name__, static_folder="web", static_url_path="")
IBKR = "https://stadium-romance-dublin-stamps.trycloudflare.com/v1/api"
SESSION_MINUTES = 60
MAX_PRICE = 5.0
MIN_PRICE = 0.10
ORDER_QTY = 1
PLACE_ORDERS = True
HISTORY_FILE = "history.json"
WATCHLIST = ["SNDL","NOK","BB","PLUG","SOFI","NIO","RIOT","MARA","OPEN","BBD","CX","GOLD","AMC"]
def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE) as f: return json.load(f)
        except: pass
    return {"sessions":[], "signals":[]}
def save_history(d):
    try:
        with open(HISTORY_FILE,"w") as f: json.dump(d,f,indent=2)
    except Exception as e: print("save err", e)
HISTORY = load_history()
STATE = {"status":"idle","session_id":None,"started_at":None,"ends_at":None,"pnl":0.0,"trades":[],"signals":[],"day_pnl":0.0,"day_trades":0,"account_id":None,"last_error":""}
_stop = threading.Event()
_thread = None
_lock = threading.Lock()
def ibkr_get(path, params=None):
    try:
        r = requests.get(f"{IBKR}{path}", params=params, verify=False, timeout=12)
        return r.json() if r.status_code==200 else None
    except: return None
def ibkr_post(path, data=None):
    try:
        r = requests.post(f"{IBKR}{path}", json=data or {}, verify=False, timeout=20)
        return r.json() if r.status_code in (200,201) else None
    except: return None
def ibkr_status():
    data = ibkr_get("/iserver/auth/status")
    if not data: return {"ok":False,"msg":"Gateway topilmadi"}
    if data.get("authenticated") and data.get("connected"): return {"ok":True,"msg":"IBKR demo ulangan","data":data}
    return {"ok":False,"msg":"IBKR login qilinmagan"}
def get_account_id():
    if STATE["account_id"]: return STATE["account_id"]
    data = ibkr_get("/iserver/accounts")
    if isinstance(data, dict):
        acc = data.get("accounts") or data.get("selectedAccount")
        if isinstance(acc, list) and acc: STATE["account_id"]=acc[0]; return STATE["account_id"]
        if isinstance(acc, str) and acc: STATE["account_id"]=acc; return STATE["account_id"]
    data2 = ibkr_get("/portfolio/accounts")
    if isinstance(data2, list) and data2:
        a=data2[0]
        STATE["account_id"]=a.get("id") or a.get("accountId") or a.get("account")
        return STATE["account_id"]
    return None
def search_conid(symbol):
    data = ibkr_get("/iserver/secdef/search", params={"symbol":symbol})
    if not data or not isinstance(data, list): return None
    for item in data:
        if item.get("conid"): return int(item["conid"])
    return None
def snapshot_price(conid):
    data = ibkr_get("/iserver/marketdata/snapshot", params={"conids":str(conid),"fields":"31,84,86"})
    if not data or not isinstance(data, list) or not data:
        ibkr_get("/iserver/marketdata/snapshot", params={"conids":str(conid),"fields":"31"})
        time.sleep(0.8)
        data = ibkr_get("/iserver/marketdata/snapshot", params={"conids":str(conid),"fields":"31,84,86"})
    if not data or not isinstance(data, list) or not data: return None
    row = data[0]
    for key in ("31", 31):
        if key in row and row[key] not in (None,"","N/A"):
            try: return float(str(row[key]).replace(",",""))
            except: pass
    return None
def is_penny(price): return price is not None and MIN_PRICE <= price <= MAX_PRICE
def make_levels(price):
    atr = max(price*0.03, 0.02)
    return {"entry":round(price,4),"stop":round(price-atr*1.5,4),"t1":round(price+atr*2,4),"t2":round(price+atr*3.5,4)}
def place_demo_order(symbol, conid, qty, limit_price):
    acc = get_account_id()
    if not acc: return {"ok":False,"error":"Account topilmadi"}
    order = {"conid":conid,"orderType":"LMT","side":"BUY","quantity":qty,"price":limit_price,"tif":"DAY","outsideRTH":True}
    res = ibkr_post(f"/iserver/account/{acc}/orders", {"orders":[order]})
    if res is None: res = ibkr_post(f"/iserver/account/{acc}/order", order)
    return {"ok":bool(res),"raw":res}
def remaining_sec():
    if STATE["status"] != "running" or not STATE["ends_at"]: return 0
    return max(0, int((STATE["ends_at"] - datetime.now(timezone.utc)).total_seconds()))
def scan_once():
    if STATE["status"] != "running": return
    with _lock:
        if len([s for s in STATE["signals"] if s.get("status")=="active"]) >= 3: return
    for sym in WATCHLIST:
        if _stop.is_set() or STATE["status"] != "running": return
        with _lock:
            if any(s.get("symbol")==sym and s.get("status")=="active" for s in STATE["signals"]): continue
        try:
            conid = search_conid(sym)
            if not conid: continue
            price = snapshot_price(conid)
            if not is_penny(price): continue
            levels = make_levels(price)
            sig = {"symbol":sym,"conid":conid,"side":"BUY","price":price,"entry":levels["entry"],"stop":levels["stop"],"t1":levels["t1"],"t2":levels["t2"],"status":"active","time":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),"reason":f"Penny · last ${price:.4f}"}
            if PLACE_ORDERS: sig["order"] = place_demo_order(sym, conid, ORDER_QTY, levels["entry"])
            with _lock:
                STATE["signals"].insert(0, sig)
                STATE["trades"].append({"symbol":sym,"side":"BUY","qty":ORDER_QTY,"entry":levels["entry"],"stop":levels["stop"],"t1":levels["t1"],"t2":levels["t2"],"status":"open"})
            print("SIGNAL", sym, price)
            return
        except Exception as e:
            STATE["last_error"] = str(e)
def session_loop():
    print("[SESSION]", STATE["session_id"], "start")
    get_account_id()
    while not _stop.is_set():
        if remaining_sec() <= 0:
            STATE["status"] = "completed"
            STATE["day_pnl"] += STATE["pnl"]
            STATE["day_trades"] += len(STATE["trades"])
            with _lock:
                sess = {"session_id":STATE["session_id"],"started_at":STATE.get("started_at"),"ended_at":datetime.now(timezone.utc).isoformat(),"pnl":STATE["pnl"],"trades":len(STATE["trades"]),"signals":list(STATE["signals"])}
                HISTORY["sessions"].insert(0, sess)
                HISTORY["signals"] = list(STATE["signals"]) + HISTORY.get("signals", [])
                save_history(HISTORY)
            print("[SESSION] completed")
            break
        try: scan_once()
        except Exception as e: print("loop err", e)
        _stop.wait(20)
    print("[SESSION] end")
@app.get("/api/health")
def health(): return jsonify({"ok":True})
@app.get("/api/ibkr")
def api_ibkr(): return jsonify(ibkr_status())
@app.get("/api/session")
def api_session():
    with _lock:
        signals = list(STATE["signals"][:10])
        trades = list(STATE["trades"])
    return jsonify({"status":STATE["status"],"session_id":STATE["session_id"],"remaining_sec":remaining_sec(),"pnl":STATE["pnl"],"trades":len(trades),"day_pnl":STATE["day_pnl"],"day_trades":STATE["day_trades"],"signals":signals,"last_error":STATE["last_error"],"plan":"Elite","capital":2500,"duration_min":SESSION_MINUTES,"max_price":MAX_PRICE})
@app.get("/api/history")
def api_history(): return jsonify(HISTORY)
@app.post("/api/session/start")
def api_session_start():
    global _thread
    st = ibkr_status()
    if not st["ok"]: return jsonify({"ok":False,"error":st["msg"]}), 400
    if STATE["status"]=="running": return jsonify({"ok":False,"error":"Session allaqachon ishlayapti"}), 400
    now = datetime.now(timezone.utc)
    STATE["status"]="running"
    STATE["session_id"]=f"S-{int(time.time())%100000}"
    STATE["started_at"]=now.isoformat()
    STATE["ends_at"]=now + timedelta(minutes=SESSION_MINUTES)
    STATE["pnl"]=0.0
    STATE["trades"]=[]
    STATE["signals"]=[]
    STATE["last_error"]=""
    get_account_id()
    _stop.clear()
    _thread = threading.Thread(target=session_loop, daemon=True)
    _thread.start()
    return jsonify({"ok":True})
@app.post("/api/session/stop")
def api_session_stop():
    if STATE["status"] != "running": return jsonify({"ok":False,"error":"Faol session yo'q"}), 400
    _stop.set()
    STATE["status"]="stopped"
    STATE["day_pnl"] += STATE["pnl"]
    STATE["day_trades"] += len(STATE["trades"])
    with _lock:
        sess = {"session_id":STATE["session_id"],"started_at":STATE.get("started_at"),"ended_at":datetime.now(timezone.utc).isoformat(),"pnl":STATE["pnl"],"trades":len(STATE["trades"]),"signals":list(STATE["signals"])}
        HISTORY["sessions"].insert(0, sess)
        HISTORY["signals"] = list(STATE["signals"]) + HISTORY.get("signals", [])
        save_history(HISTORY)
    return jsonify({"ok":True})

CURRENT_TF = "5min"

@app.post("/api/timeframe")
def set_timeframe():
    global CURRENT_TF
    data = request.get_json() or {}
    CURRENT_TF = data.get("tf", "5min")
    return jsonify({"ok": True, "tf": CURRENT_TF})

@app.get("/api/timeframe")
def get_timeframe():
    return jsonify({"tf": CURRENT_TF})

@app.get("/")
def index(): return send_from_directory("web", "index.html")
@app.get("/<path:path>")
def static_proxy(path): return send_from_directory("web", path)
if __name__ == "__main__":
    print("POWERTRADING + history")
    print("Sayt: http://0.0.0.0:8080")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)), debug=False)