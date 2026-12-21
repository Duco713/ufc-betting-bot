"""Experiment: welke edge-drempel en welke inzetmethode?

Vooraf vastgelegd (21-12-2026, vóór het draaien):
  * Varianten: edge-drempel 2 / 3 / 5 / 8 %  x  inzet ¼ Kelly (max 2%) of vast 1% van de bankroll. Max 6% per event.
  * Kiezen op 2017-2023 (selectie): de variant met de hoogste ROI, mits >= 100 bets.
  * Controle op 2024 - mrt 2026: de gekozen variant vervangt de huidige (3%, ¼ Kelly) alleen als hij daar
    ook een hogere ROI heeft dan de huidige. Anders blijft alles zoals het is.
  * Extra (alleen ter info): de afgelopen 2 maanden (okt-dec 2026, Unibet-slotprijs).
Kansen = model + markt (walk-forward, reports/backtest_with_odds.csv), inzetten op slotodds.

    .venv/bin/python -m src.models.threshold_sweep
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import db
from src.models.recent_backtest import history_frame, kelly, recent_frame
from src.models.train import REPORT_DIR

EDGES = [0.02, 0.03, 0.05, 0.08]
STAKES = {"kelly": "¼ Kelly (max 2%)", "flat": "Vast 1%"}
CURRENT = (0.03, "kelly")
SEL, HOLD = ("2017-01-01", "2024-01-01"), ("2024-01-01", "2027-01-01")


def sim(D: pd.DataFrame, edge_min: float, stake: str) -> dict:
    bank, staked, n, wins, peak, mdd = 1000.0, 0.0, 0, 0, 1000.0, 0.0
    for _, g in D.sort_values("date").groupby("event", sort=False):
        p, m = g.pf.values, g.mkt.values
        side_a = p - m >= 0
        pp = np.where(side_a, p, 1 - p)
        dd = np.where(side_a, g.da.values, g.db.values)
        edge = np.abs(p - m)
        k = np.array([kelly(a, b) for a, b in zip(pp, dd)])
        ok = (edge >= edge_min) & (k > 0)            # alleen met positieve verwachte winst
        if not ok.any():
            continue
        frac = np.clip(k * 0.25, 0, 0.02) if stake == "kelly" else np.full(len(k), 0.01)
        frac = np.where(ok, frac, 0)
        if frac.sum() > 0.06:
            frac = frac * 0.06 / frac.sum()
        y = g.y.values
        ev_bank = bank
        for i in np.flatnonzero(ok):
            st = frac[i] * ev_bank
            won = (y[i] == 1) == side_a[i]
            bank += st * (dd[i] - 1) if won else -st
            staked += st
            n += 1
            wins += won
        peak, mdd = max(peak, bank), max(mdd, 1 - bank / peak)
    return {"bets": n, "hit": wins / n if n else np.nan, "bank": bank,
            "roi": (bank - 1000) / staked if staked else np.nan, "mdd": mdd}


def main() -> int:
    H = history_frame()
    R, _ = recent_frame(db.connect())
    parts = {"sel": H[(H.date >= SEL[0]) & (H.date < SEL[1])], "hold": H[(H.date >= HOLD[0]) & (H.date < HOLD[1])], "recent": R}
    res = {(e, s): {k: sim(d, e, s) for k, d in parts.items()} for e in EDGES for s in STAKES}
    elig = {v: r for v, r in res.items() if r["sel"]["bets"] >= 100}
    best = max(elig, key=lambda v: elig[v]["sel"]["roi"])
    cur = res[CURRENT]
    adopt = best != CURRENT and res[best]["hold"]["roi"] > cur["hold"]["roi"]

    name = lambda v: f"Edge ≥ {v[0]:.0%}, {STAKES[v[1]]}" + (" **(huidig)**" if v == CURRENT else "")
    f = lambda s: f"{s['bets']} | {s['roi']:+.1%} | €{s['bank']:,.0f}" if s["bets"] else "0 | – | €1,000"
    lines = ["# Experiment: edge-drempel en inzetmethode", "",
             "Vooraf vastgelegd: kiezen op 2017-2023 (hoogste ROI, min. 100 bets); alleen overnemen als de keuze op "
             "2024 - mrt 2026 ook beter is dan de huidige instelling. Start telkens €1.000, max 6% per event.", "",
             "| Variant | Selectie 2017-23: bets | ROI | eind | Controle 2024-26: bets | ROI | eind | Okt-dec 2026: bets | ROI | eind |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for v, r in res.items():
        lines.append(f"| {name(v)}{' ← gekozen' if v == best else ''} | {f(r['sel'])} | {f(r['hold'])} | {f(r['recent'])} |")
    lines += ["", "## Oordeel", "",
              f"Beste op de selectie: **{name(best)}** (ROI {res[best]['sel']['roi']:+.1%} tegen {cur['sel']['roi']:+.1%} huidig).",
              f"Op de controleperiode: {res[best]['hold']['roi']:+.1%} tegen {cur['hold']['roi']:+.1%} huidig → "
              + ("**overnemen**." if adopt else ("**huidige instelling blijft** (die was al de beste)." if best == CURRENT
                                                 else "**niet overnemen**: de winst op de selectie houdt geen stand."))]
    md = "\n".join(lines) + "\n"
    (REPORT_DIR / "threshold_sweep.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
