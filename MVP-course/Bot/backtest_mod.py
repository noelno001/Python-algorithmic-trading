from dataclasses import dataclass
from typing import Optional, List
from enum import Enum, auto

class Side(str, Enum):
    LONG = "long"
    SHORT = "short"

@dataclass
class Bar:
    o: float; h: float; l: float; c: float

@dataclass
class LimitOrder:
    id: int
    created_idx: int   # на каком баре создан (на закрытии)
    side: Side
    entry: float
    sl: Optional[float]
    tp: Optional[float]
    active_from: int   # с какого бара ордер активен (обычно created_idx + 1)
    linked_tag: Optional[str] = None  # любой ярлык/идентификатор стратегии

@dataclass
class Position:
    id: int
    opened_idx: int
    side: Side
    entry: float
    sl: Optional[float]
    tp: Optional[float]
    tag: Optional[str] = None

@dataclass
class Trade:
    pos_id: int
    open_idx: int
    close_idx: int
    side: Side
    entry: float
    exit: float
    exit_reason: str  # 'tp'/'sl'/'manual'
    pnl: float

def price_touches(level: float, bar: Bar) -> bool:
    return (bar.l <= level <= bar.h)

def intrabar_exit_price(side: Side, sl: Optional[float], tp: Optional[float], bar: Bar,
                        tp_sl_priority: str = "sl_first") -> Optional[tuple]:
    """
    Возвращает (exit_price, reason) если внутри бара задет SL/TP.
    Порядок разрешения:
      - 'sl_first' (консервативно),
      - 'tp_first'  (агрессивно),
      - 'open_first' (если open ближе/внутри).
    """
    sl_hit = (sl is not None) and price_touches(sl, bar)
    tp_hit = (tp is not None) and price_touches(tp, bar)

    if not sl_hit and not tp_hit:
        return None

    if sl_hit and tp_hit:
        if tp_sl_priority == "sl_first":
            return (sl, "sl")
        elif tp_sl_priority == "tp_first":
            return (tp, "tp")
        else:  
            # если open вне диапазона SL/TP, отдаём ближний к open
            o = bar.o
            d_sl = abs(o - sl) if sl is not None else float("inf")
            d_tp = abs(o - tp) if tp is not None else float("inf")
            return (sl, "sl") if d_sl <= d_tp else (tp, "tp")

    if sl_hit:
        return (sl, "sl")
    if tp_hit:
        return (tp, "tp")
    return None

class Backtester:
    def __init__(self,
                 tp_sl_priority: str = "sl_first",
                 process_positions_first: bool = True,
                 cancel_pending_if_tp_touched: bool = True):
        """
        tp_sl_priority: 'sl_first' | 'tp_first' | 'open_first'
        process_positions_first: сначала закрываем активные позиции, потом заполняем новые ордера (консервативно)
        cancel_pending_if_tp_touched: снимать невыполненную лимитку, если достигнут её tp на баре
        """
        self.tp_sl_priority = tp_sl_priority
        self.process_positions_first = process_positions_first
        self.cancel_pending_if_tp_touched = cancel_pending_if_tp_touched

        self._next_order_id = 1
        self._next_pos_id = 1

        self.active_orders: List[LimitOrder] = []
        self.active_positions: List[Position] = []
        self.trades: List[Trade] = []

        # очередь новых ордеров, добавленных на закрытии бара i (активны с i+1)
        self._order_queue_nextbar: List[LimitOrder] = []

    def submit_limit(self, bar_idx: int, side: Side, entry: float,
                     sl: Optional[float], tp: Optional[float], tag: Optional[str] = None):
        lo = LimitOrder(
            id=self._next_order_id,
            created_idx=bar_idx,
            side=side,
            entry=float(entry),
            sl=float(sl) if sl is not None else None,
            tp=float(tp) if tp is not None else None,
            active_from=bar_idx + 1,
            linked_tag=tag
        )
        self._next_order_id += 1
        self._order_queue_nextbar.append(lo)

    def flush_orders_to_active(self, bar_idx: int):
        """Активируем ордера, чей active_from == bar_idx."""
        carry = []
        for lo in self._order_queue_nextbar:
            if lo.active_from == bar_idx:
                self.active_orders.append(lo)
            else:
                carry.append(lo)
        self._order_queue_nextbar = carry

    def on_bar(self, bar_idx: int, bar: Bar):
        # Активируем «вчерашние» ордера
        self.flush_orders_to_active(bar_idx)

        if self.process_positions_first:
            self._process_positions(bar_idx, bar)
            self._process_orders(bar_idx, bar)
        else:
            self._process_orders(bar_idx, bar)
            self._process_positions(bar_idx, bar)

    def _process_orders(self, bar_idx: int, bar: Bar):
        """Проверяем исполнение лимиток и их возможную отмену по логике TP-касания."""
        still_active: List[LimitOrder] = []
        for lo in self.active_orders:
            filled = False

            # 1) отмена по касанию TP без входа (опционально)
            if self.cancel_pending_if_tp_touched and lo.tp is not None:
                if price_touches(lo.tp, bar):
                    # если цена уже добежала до целевого TP этой идеи — снимаем ордер
                    # важно: проверяем до возможной отработки entry
                    still_active.append(lo)  # поместим временно...
                    # но если ордер не заполнен -> просто НЕ переносим дальше (т.е. не добавим)
                    continue  # пропускаем check fill; фактически — отмена
            # 2) исполнение лимитки
            if price_touches(lo.entry, bar):
                # открываем позицию ровно по entry
                pos = Position(
                    id=self._next_pos_id,
                    opened_idx=bar_idx,
                    side=lo.side,
                    entry=lo.entry,
                    sl=lo.sl,
                    tp=lo.tp,
                    tag=lo.linked_tag,
                )
                self._next_pos_id += 1
                self.active_positions.append(pos)
                filled = True

            # если не исполнился и не снят — остаётся в списке
            if not filled:
                still_active.append(lo)

        # в списке оставляем только реальные неисполненные (и не отмененные) ордера
        self.active_orders = [lo for lo in still_active if not (
            self.cancel_pending_if_tp_touched and lo.tp is not None and price_touches(lo.tp, bar)
        )]

    def _process_positions(self, bar_idx: int, bar: Bar):
        """Проверяем SL/TP по всем открытым позициям."""
        survivors: List[Position] = []
        for pos in self.active_positions:
            hit = intrabar_exit_price(pos.side, pos.sl, pos.tp, bar, self.tp_sl_priority)
            if hit is None:
                survivors.append(pos)
                continue
            exit_px, reason = hit
            pnl = (exit_px - pos.entry) if pos.side == Side.LONG else (pos.entry - exit_px)
            self.trades.append(Trade(
                pos_id=pos.id,
                open_idx=pos.opened_idx,
                close_idx=bar_idx,
                side=pos.side,
                entry=pos.entry,
                exit=exit_px,
                exit_reason=reason,
                pnl=pnl
            ))
            # позиция закрыта — не возвращаем её в survivors
        self.active_positions = survivors

    def trades_df(self):
        import pandas as pd
        if not self.trades:
            import pandas as pd
            return pd.DataFrame(columns=["pos_id","open_idx","close_idx","side","entry","exit","exit_reason","pnl"])
        return pd.DataFrame([t.__dict__ for t in self.trades])

    def orders_df(self):
        import pandas as pd
        rows = [o.__dict__ for o in self.active_orders] + [o.__dict__ for o in self._order_queue_nextbar]
        if not rows:
            return pd.DataFrame(columns=["id","created_idx","side","entry","sl","tp","active_from","linked_tag"])
        return pd.DataFrame(rows)
