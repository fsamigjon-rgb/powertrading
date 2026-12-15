"""
PennyFinance — Bot Integration Snippet
=====================================
penny_bot_v4_final.py faylingizga qo'shish uchun tayyor bo'laklar.

QANDAY QO'SHISH:
1. session_engine.py ni bot bilan bir papkaga qo'ying
2. Quyidagi kodlarni botingizga qo'shing
3. /start_session va /stop_session buyruqlarini ulang
"""

# ============================================================
# 1. Import (botning yuqori qismiga)
# ============================================================
# from session_engine import SessionEngine

# ============================================================
# 2. Global engine saqlash
# ============================================================
# PF_ENGINES = {}   # user_id -> SessionEngine

# ============================================================
# 3. Engine olish / yaratish
# ============================================================
def get_pf_engine(user_id: int, plan: str = "Elite", capital: float = 2500.0):
    """
    Har bir foydalanuvchi uchun alohida SessionEngine.
    Sizning mavjud funksiyalaringizni uzatadi.
    """
    global PF_ENGINES
    if user_id not in PF_ENGINES:
        PF_ENGINES[user_id] = SessionEngine(
            user_id=user_id,
            plan=plan,
            capital=capital,
            # === Sizning real funksiyalaringiz ===
            cp_eval_fn=cp_eval_us,                 # 15965
            agent_ai_decide_fn=agent_ai_decide,   # 8734
            agent_on_signal_fn=agent_on_signal,   # 8784  ← asosiy
            ibkr_submit_fn=ibkr_submit,           # 9302
            # get_market_data_fn=...,            # kerak bo'lsa
            on_trade=_pf_on_trade,
            on_session_end=_pf_on_session_end,
            watchlist=["AAPL","NVDA","MSFT","GOOGL","AMZN","META","TSLA","AMD","NFLX","CRM"],
        )
    return PF_ENGINES[user_id]


# ============================================================
# 4. Callbacklar — Mini App / Telegram ga xabar
# ============================================================
def _pf_on_trade(trade, session):
    """Har bir yangi trade ochilganda"""
    msg = (
        f"🟢 <b>{trade.symbol}</b> {trade.side.upper()}\n"
        f"Entry: ${trade.entry:.2f}\n"
        f"Stop: ${trade.stop:.2f} | T1: ${trade.t1:.2f} | T2: ${trade.t2:.2f}\n"
        f"AI: {trade.confidence}/10 · {trade.reason[:80]}"
    )
    # send_telegram_message(session.user_id, msg)   # o'zingizning yuborish funksiyangiz
    print(f"[PF Trade] {msg}")


def _pf_on_session_end(session):
    """Session tugaganda hisobot"""
    wins = len([t for t in session.trades if t.pnl > 0])
    msg = (
        f"📊 Session <b>{session.session_id}</b> tugadi\n"
        f"P&L: ${session.pnl:+.2f}\n"
        f"Trades: {len(session.trades)} · Wins: {wins}\n"
        f"Plan: {session.plan}"
    )
    # send_telegram_message(session.user_id, msg)
    print(f"[PF Session End] {msg}")


# ============================================================
# 5. Telegram buyruqlari
# ============================================================
def cmd_start_session(update, context):
    uid = update.effective_user.id
    # plan va capital ni user ma'lumotidan oling
    eng = get_pf_engine(uid, plan="Elite", capital=2500.0)
    res = eng.start_session()
    if res["ok"]:
        s = res["session"]
        update.message.reply_text(
            f"✅ Session {s['session_id']} boshlandi\n"
            f"Davomiyligi: {s['duration_min']} daqiqa\n"
            f"AI Copilot ishlayapti..."
        )
    else:
        update.message.reply_text(f"❌ {res.get('error', 'Xato')}")


def cmd_stop_session(update, context):
    uid = update.effective_user.id
    eng = get_pf_engine(uid)
    res = eng.stop_session()
    if res["ok"]:
        s = res["session"]
        update.message.reply_text(
            f"⏹ Session to'xtatildi\nP&L: ${s['pnl']:+.2f}"
        )
    else:
        update.message.reply_text(f"❌ {res.get('error', 'Faol session yo‘q')}")


def cmd_session_status(update, context):
    uid = update.effective_user.id
    eng = get_pf_engine(uid)
    st = eng.get_status()
    if st["status"] == "idle":
        update.message.reply_text("Hozir faol session yo‘q.")
        return
    s = st["session"]
    left = st["remaining_sec"]
    update.message.reply_text(
        f"📡 Session {s['session_id']} · {st['status']}\n"
        f"Qolgan vaqt: {left//60}m {left%60}s\n"
        f"P&L: ${s['pnl']:+.2f}\n"
        f"Trades: {len(s['trades'])}"
    )


# ============================================================
# 6. Handlerlarni qo'shish (botingizdagi dispatcher ga)
# ============================================================
# dp.add_handler(CommandHandler("start_session", cmd_start_session))
# dp.add_handler(CommandHandler("stop_session", cmd_stop_session))
# dp.add_handler(CommandHandler("session", cmd_session_status))
