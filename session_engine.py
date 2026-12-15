"""
PennyFinance — Session Engine (v2)
Moslashtirilgan: cp_eval_us → agent_ai_decide → agent_on_signal → ibkr_submit
"""

import time
import threading
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Callable, Any
from dataclasses import dataclass, field, asdict
from enum import Enum


class SessionStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    STOPPED = "stopped"


@dataclass
class Trade:
    symbol: str
    side: str                    # "buy" / "sell"
    qty: float
    entry: float
    stop: float
    t1: float
    t2: float
    pnl: float = 0.0
    status: str = "open"         # open / closed / stopped
    opened_at: str = ""
    closed_at: Optional[str] = None
    reason: str = ""
    kind: str = "COPILOT"
    strong: bool = False
    confidence: int = 0
    order_id: Optional[str] = None
    score: Optional[int] = None
    of: Optional[int] = None

    def to_dict(self):
        return asdict(self)


@dataclass
class Session:
    session_id: str
    user_id: int
    plan: str
    capital: float
    duration_min: int = 60
    status: SessionStatus = SessionStatus.IDLE
    started_at: Optional[str] = None
    ends_at: Optional[str] = None
    trades: List[Trade] = field(default_factory=list)
    pnl: float = 0.0
    fee_rate: float = 0.03
    max_positions: int = 5
    risk_per_trade: float = 0.015

    def to_dict(self):
        d = asdict(self)
        d["status"] = self.status.value
        d["trades"] = [t.to_dict() for t in self.trades]
        return d


class SessionEngine:
    """
    Sizning botingizdagi oqimga mos:
    1. cp_eval_us() → texnik signal
    2. agent_ai_decide() → AI qarori
    3. agent_on_signal() → filtrlar + hajm + ibkr_submit
    """

    def __init__(
        self,
        user_id: int,
        plan: str = "Elite",
        capital: float = 2500.0,
        cp_eval_fn: Optional[Callable] = None,
        agent_ai_decide_fn: Optional[Callable] = None,
        agent_on_signal_fn: Optional[Callable] = None,
        ibkr_submit_fn: Optional[Callable] = None,
        get_market_data_fn: Optional[Callable] = None,
        on_trade: Optional[Callable] = None,
        on_session_end: Optional[Callable] = None,
        watchlist: Optional[List[str]] = None,
    ):
        self.user_id = user_id
        self.plan = plan
        self.capital = capital

        self.cp_eval_fn = cp_eval_fn
        self.agent_ai_decide_fn = agent_ai_decide_fn
        self.agent_on_signal_fn = agent_on_signal_fn
        self.ibkr_submit_fn = ibkr_submit_fn
        self.get_market_data_fn = get_market_data_fn

        self.on_trade = on_trade
        self.on_session_end = on_session_end
        self.watchlist = watchlist or ["AAPL", "NVDA", "MSFT", "GOOGL", "AMZN", "META", "TSLA", "AMD"]

        self.session: Optional[Session] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._session_counter = 0

        self.plan_config = {
            "Core":      {"duration": 20, "fee": 0.10, "pause_h": 6},
            "Prime":     {"duration": 25, "fee": 0.07, "pause_h": 6},
            "Private":   {"duration": 30, "fee": 0.05, "pause_h": 4},
            "Elite":     {"duration": 60, "fee": 0.03, "pause_h": 3},
            "Sovereign": {"duration": 60, "fee": 0.00, "pause_h": 2},
        }

    def _cfg(self):
        return self.plan_config.get(self.plan, self.plan_config["Elite"])

    def start_session(self) -> Dict:
        if self.session and self.session.status == SessionStatus.RUNNING:
            return {"ok": False, "error": "Session already running"}

        cfg = self._cfg()
        self._session_counter += 1
        sid = f"S-{self._session_counter}"
        now = datetime.utcnow()
        ends = now + timedelta(minutes=cfg["duration"])

        self.session = Session(
            session_id=sid,
            user_id=self.user_id,
            plan=self.plan,
            capital=self.capital,
            duration_min=cfg["duration"],
            status=SessionStatus.RUNNING,
            started_at=now.isoformat() + "Z",
            ends_at=ends.isoformat() + "Z",
            fee_rate=cfg["fee"],
        )

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        return {"ok": True, "session": self.session.to_dict()}

    def stop_session(self) -> Dict:
        if not self.session or self.session.status != SessionStatus.RUNNING:
            return {"ok": False, "error": "No active session"}
        self._stop_event.set()
        self.session.status = SessionStatus.STOPPED
        if self.on_session_end:
            self.on_session_end(self.session)
        return {"ok": True, "session": self.session.to_dict()}

    def get_status(self) -> Dict:
        if not self.session:
            return {"status": "idle", "session": None}
        return {
            "status": self.session.status.value,
            "session": self.session.to_dict(),
            "remaining_sec": self._remaining_seconds(),
        }

    def _remaining_seconds(self) -> int:
        if not self.session or not self.session.ends_at:
            return 0
        ends = datetime.fromisoformat(self.session.ends_at.replace("Z", ""))
        return max(0, int((ends - datetime.utcnow()).total_seconds()))

    def _run_loop(self):
        print(f"[PF Session {self.session.session_id}] started")
        while not self._stop_event.is_set():
            if self._remaining_seconds() <= 0:
                self.session.status = SessionStatus.COMPLETED
                if self.on_session_end:
                    self.on_session_end(self.session)
                break

            for sym in self.watchlist:
                if self._stop_event.is_set():
                    break
                try:
                    self._process_symbol(sym)
                except Exception as e:
                    print(f"[PF Error] {sym}: {e}")

            self._stop_event.wait(timeout=15)

        print(f"[PF Session {self.session.session_id}] ended | PnL: {self.session.pnl:.2f}")

    def _process_symbol(self, symbol: str):
        open_count = len([t for t in self.session.trades if t.status == "open"])
        if open_count >= self.session.max_positions:
            return

        d = None
        if self.get_market_data_fn:
            d = self.get_market_data_fn(symbol)
        if not d:
            return

        tech = None
        if self.cp_eval_fn:
            tech = self.cp_eval_fn(d)
        if not tech or tech.get("status") not in ("STRONG_BUY", "WATCH"):
            return

        # Asosiy yo'l — sizning agent_on_signal
        if self.agent_on_signal_fn:
            atr = tech.get("atr") or (tech.get("price", 0) * 0.02)
            price = tech.get("price", 0)
            levels = {
                "entry": price,
                "stop": round(price - atr * 1.5, 2),
                "t1": round(price + atr * 2.0, 2),
                "t2": round(price + atr * 3.5, 2),
            }
            self.agent_on_signal_fn(symbol, tech, "COPILOT", levels=levels)
            return

        self._manual_signal_path(symbol, tech)

    def _manual_signal_path(self, symbol: str, tech: Dict):
        price = tech.get("price", 0)
        atr = tech.get("atr", 0) or (price * 0.02)

        levels = {
            "entry": price,
            "stop": round(price - atr * 1.5, 2),
            "t1": round(price + atr * 2.0, 2),
            "t2": round(price + atr * 3.5, 2),
        }

        action, confidence, reason = "skip", 0, ""
        if self.agent_ai_decide_fn:
            result = self.agent_ai_decide_fn(symbol, tech, "COPILOT", {}, {}, levels)
            if result:
                action, confidence, reason = result

        if action != "buy":
            return

        risk_amount = self.capital * self.session.risk_per_trade
        stop_dist = abs(levels["entry"] - levels["stop"]) or 0.01
        qty = max(1, int(risk_amount / stop_dist))

        job = {
            "op": "buy",
            "sym": symbol,
            "qty": qty,
            "price": levels["entry"],
            "stop": levels["stop"],
            "target": levels["t1"],
            "t2": levels["t2"],
            "strong": tech.get("status") == "STRONG_BUY",
            "kind": "COPILOT",
            "reason": reason,
            "confidence": confidence,
        }

        order_ok = False
        order_id = None
        if self.ibkr_submit_fn:
            try:
                res = self.ibkr_submit_fn(job)
                order_ok = bool(res)
                if isinstance(res, dict):
                    order_id = res.get("order_id")
            except Exception as e:
                print(f"[IBKR submit error] {e}")
                return

        if not order_ok and self.ibkr_submit_fn:
            return

        trade = Trade(
            symbol=symbol,
            side="buy",
            qty=qty,
            entry=levels["entry"],
            stop=levels["stop"],
            t1=levels["t1"],
            t2=levels["t2"],
            opened_at=datetime.utcnow().isoformat() + "Z",
            reason=reason or tech.get("status", ""),
            kind="COPILOT",
            strong=job["strong"],
            confidence=confidence,
            order_id=order_id,
            score=tech.get("score"),
            of=tech.get("of"),
        )
        self.session.trades.append(trade)
        if self.on_trade:
            self.on_trade(trade, self.session)
