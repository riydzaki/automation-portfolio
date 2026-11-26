"""Event-driven strategy backtesting engine for odds/line streams."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OddsTick:
    """Single historical or live line observation."""

    event_id: str
    timestamp: str
    bookmaker: str
    implied_fair_odds: float
    offered_odds: float


@dataclass(frozen=True)
class StrategyConfig:
    """Execution rules for automated value-bet evaluation."""

    initial_bankroll: float = 1000.0
    min_edge_pct: float = 3.0
    kelly_fraction: float = 0.25
    max_stake_pct: float = 0.05


@dataclass(frozen=True)
class TradeRecord:
    """Single simulated position produced by the backtest."""

    event_id: str
    bookmaker: str
    stake: float
    offered_odds: float
    edge_pct: float
    won: bool
    pnl: float
    bankroll_after: float


@dataclass(frozen=True)
class BacktestReport:
    """Aggregated summary metrics for a completed strategy run."""

    starting_bankroll: float
    ending_bankroll: float
    total_trades: int
    wins: int
    roi_pct: float
    max_drawdown_pct: float
    trades: list[TradeRecord]


class OutcomeLookup(Protocol):
    """Protocol returning whether a given event settled as a win."""

    def __call__(self, event_id: str) -> bool: ...


def compute_edge_pct(implied_fair_odds: float, offered_odds: float) -> float:
    """Return expected edge percentage relative to fair implied probability."""
    if implied_fair_odds <= 1.0 or offered_odds <= 1.0:
        return 0.0
    fair_prob = 1.0 / implied_fair_odds
    expected_value = fair_prob * offered_odds - 1.0
    return round(expected_value * 100.0, 2)


def compute_fractional_kelly_stake(
    bankroll: float,
    implied_fair_odds: float,
    offered_odds: float,
    kelly_fraction: float,
    max_stake_pct: float,
) -> float:
    """Size a stake safely using capped fractional Kelly criterion."""
    if bankroll <= 0 or implied_fair_odds <= 1.0 or offered_odds <= 1.0:
        return 0.0
    fair_prob = 1.0 / implied_fair_odds
    b = offered_odds - 1.0
    full_kelly = (fair_prob * offered_odds - 1.0) / b
    if full_kelly <= 0:
        return 0.0
    capped_pct = min(full_kelly * kelly_fraction, max_stake_pct)
    return round(bankroll * capped_pct, 2)


def run_backtest(
    ticks: list[OddsTick],
    outcomes: OutcomeLookup,
    config: StrategyConfig,
) -> BacktestReport:
    """Replay historical ticks sequentially without look-ahead bias."""
    bankroll = config.initial_bankroll
    peak = bankroll
    max_drawdown_pct = 0.0
    total_staked = 0.0
    wins = 0
    trades: list[TradeRecord] = []

    for tick in ticks:
        edge_pct = compute_edge_pct(tick.implied_fair_odds, tick.offered_odds)
        if edge_pct < config.min_edge_pct:
            continue

        stake = compute_fractional_kelly_stake(
            bankroll=bankroll,
            implied_fair_odds=tick.implied_fair_odds,
            offered_odds=tick.offered_odds,
            kelly_fraction=config.kelly_fraction,
            max_stake_pct=config.max_stake_pct,
        )
        if stake <= 0 or stake > bankroll:
            continue

        won = outcomes(tick.event_id)
        pnl = round(stake * (tick.offered_odds - 1.0), 2) if won else -stake
        bankroll = round(bankroll + pnl, 2)
        total_staked += stake
        if won:
            wins += 1

        peak = max(peak, bankroll)
        drawdown_pct = ((peak - bankroll) / peak) * 100.0 if peak > 0 else 0.0
        max_drawdown_pct = max(max_drawdown_pct, drawdown_pct)

        trades.append(
            TradeRecord(
                event_id=tick.event_id,
                bookmaker=tick.bookmaker,
                stake=stake,
                offered_odds=tick.offered_odds,
                edge_pct=edge_pct,
                won=won,
                pnl=pnl,
                bankroll_after=bankroll,
            )
        )

    net_profit = bankroll - config.initial_bankroll
    roi_pct = round((net_profit / total_staked) * 100.0, 2) if total_staked > 0 else 0.0
    return BacktestReport(
        starting_bankroll=config.initial_bankroll,
        ending_bankroll=bankroll,
        total_trades=len(trades),
        wins=wins,
        roi_pct=roi_pct,
        max_drawdown_pct=round(max_drawdown_pct, 2),
        trades=trades,
    )
