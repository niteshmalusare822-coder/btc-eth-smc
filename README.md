

## Strategy profiles

`STRATEGY_PROFILE=paper_measurable` (default): PAPER PROFILE — not live,
edge unproven. 1H bias mandatory; sweep/structure/retest scored context;
parallel POI (OB+FVG tier 1, OB-only tier 2, FVG-only tier 3 visible but
never actionable); TP ladder 1.0/1.5/2.0R; 5M quality 3-bar causal
lookback; 0.5% paper risk, paper manager on (daily loss limit ₹200,
kill switch via `PAPER_KILL_SWITCH`), no live orders. Valid signals are
labelled `PAPER_BUY`/`PAPER_SELL`, never live-actionable.

`STRATEGY_PROFILE=strict`: previous identity (mandatory sweep/structure/
retest, strict OB+FVG overlap, TP 1.5/2.0/3.0R, single-bar quality,
paper manager off unless `PAPER_TRADING_ENABLED=true`).

Backtest/report endpoints accept `?profile=strict|paper_measurable`;
default follows `STRATEGY_PROFILE`.

Scalping base (paper profile): 15M parallel POI scored (tier, sweep,
structure, retest, session-VWAP alignment; minimum score 2.0), 1H bias
mandatory, 5M displacement/CHoCH trigger or 3-bar quality lookback,
pending limit entry at zone midpoint. Dashboard shows nearest POI,
score, distance and what is missing even on NO_TRADE. Paper only;
no live orders; edge unproven.
