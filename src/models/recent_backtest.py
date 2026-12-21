"""Backtest van het huidige model op recente events (na de trainingsdata) + strategie 'elk event 3 bets'.

Model: models/model.joblib (getraind t/m 8 aug 2026), dus alle events hierna zijn echt nieuw voor het model.
Odds: slotlijnen van de BestFightOdds-eventpagina's (archief), Unibet-prijs om in te zetten, marktkans = mediaan
van de sportsbooks. Strategieën:
  huidig    : edge >= 3%, ¼ Kelly op Unibet, max 2% per bet, max 6% per event
  3-per-event: altijd de 3 gevechten met de hoogste verwachte winst bij Unibet, inzet = ¼ Kelly maar minimaal 1%
               en maximaal 3% van de bankroll (dus meer geld als er meer edge is)
  3-per-event plat: idem, altijd 1%
Daarnaast dezelfde strategieën op 2017 - mrt 2026 (Kaggle-slotodds, consensus i.p.v. Unibet) voor een grotere steekproef.

    .venv/bin/python -m src.models.recent_backtest
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup  # noqa: F401  (parse_page gebruikt het)

from src import db
from src.features.build import build_all
from src.importers.kaggle import norm_name
from src.models.train import MODEL_DIR, REPORT_DIR, am_to_dec, apply_stacker, predict_sym
from src.scrapers.bestfightodds import RAW_DIR, SPORTSBOOKS, _consensus, parse_page

FROM = "2026-10-21"
BET_BOOK = "Unibet"


def archive_odds(con) -> pd.DataFrame:
    """Slotlijnen uit de bewaarde BFO-eventpagina's, gekoppeld aan de gevechten in de DB."""
    F = con.execute("SELECT fight_id, event_id, event_date, fighter_a_name a, fighter_b_name b, result_a "
                    "FROM fights WHERE event_date >= ?", [FROM]).df()
    key = {}
    for r in F.itertuples():
        key[(norm_name(r.a), norm_name(r.b))] = (r.fight_id, False)
        key[(norm_name(r.b), norm_name(r.a))] = (r.fight_id, True)
    rows = {}
    for p in sorted(RAW_DIR.glob("20261221T000000_ufc-*.html")):
        for ev in parse_page(p.read_text()):
            for f in ev["fights"]:
                k = key.get((norm_name(f["f1"]), norm_name(f["f2"])))
                if not k or not f["odds"]:
                    continue
                fid, sw = k
                books = {b: ((o2, o1) if sw else (o1, o2)) for b, (o1, o2) in f["odds"].items()}
                c = _consensus([(b, a, bb) for b, (a, bb) in books.items()])
                if not c or c["kind"] != "sportsbooks":
                    continue
                rows[fid] = {"fight_id": fid, "odds_a": c["odds_a"], "odds_b": c["odds_b"], "n_books": c["n_books"],
                             "bet_a": books.get(BET_BOOK, (None, None))[0], "bet_b": books.get(BET_BOOK, (None, None))[1]}
    return F.merge(pd.DataFrame(rows.values()), on="fight_id", how="left")


def kelly(p, d):
    return ((d - 1) * p - (1 - p)) / (d - 1)


def simulate(D: pd.DataFrame, rule: str, prob="pf") -> dict:
    """D: een rij per gevecht met date/event, y, pf (kans A), mkt (kans A), da/db (decimale odds om in te zetten)."""
    bank, staked, n, wins, peak, mdd, log = 1000.0, 0.0, 0, 0, 1000.0, 0.0, []
    for ev, g in D.sort_values("date").groupby("event", sort=False):
        g = g.copy()
        p = g[prob]
        g["side_a"] = (p - g.mkt) >= 0
        g["pp"] = np.where(g.side_a, p, 1 - p)
        g["dd"] = np.where(g.side_a, g.da, g.db)
        g["edge"] = np.where(g.side_a, p - g.mkt, g.mkt - p)
        # voor 3-per-event: de kant met de hoogste verwachte winst
        ev_a, ev_b = p * g.da - 1, (1 - p) * g.db - 1
        if rule == "huidig":
            g["k"] = [kelly(a, b) for a, b in zip(g.pp, g.dd)]
            sel = g[(g.edge >= 0.03) & (g.k > 0)]
            frac = (sel.k * 0.25).clip(upper=0.02)
        else:
            g["side_a"] = ev_a >= ev_b
            g["pp"] = np.where(g.side_a, p, 1 - p)
            g["dd"] = np.where(g.side_a, g.da, g.db)
            g["ev"] = np.maximum(ev_a, ev_b)
            sel = g.nlargest(3, "ev")
            k = pd.Series([kelly(a, b) for a, b in zip(sel.pp, sel.dd)], index=sel.index)
            frac = (k * 0.25).clip(0.01, 0.03) if rule == "3-per-event" else pd.Series(0.01, index=sel.index)
        if rule == "huidig" and frac.sum() > 0.06:
            frac = frac * 0.06 / frac.sum()
        ev_bank = bank
        for (i, r), f in zip(sel.iterrows(), frac):
            stake = f * ev_bank
            won = (r.y == 1) == r.side_a
            pnl = stake * (r.dd - 1) if won else -stake
            bank += pnl
            staked += stake
            n += 1
            wins += won
            log.append((r.date, r.event, r.pick if "pick" in r else "", stake, pnl))
        peak, mdd = max(peak, bank), max(mdd, 1 - bank / peak)
    return {"bets": n, "hit": wins / n if n else np.nan, "staked": staked, "bank": bank,
            "roi": (bank - 1000) / staked if staked else np.nan, "mdd": mdd, "avg_stake": staked / n if n else np.nan}


def recent_frame(con) -> pd.DataFrame:
    O = archive_odds(con)
    b = joblib.load(MODEL_DIR / "model.joblib")
    X = build_all(con)
    U = X.set_index("fight_id").loc[O.fight_id].reset_index()
    pm = (predict_sym(b["models"]["logreg"], U, b["cols"]) + predict_sym(b["models"]["gbm"], U, b["cols"])) / 2
    O["p_model"] = pm
    O = O[O.result_a.isin(["W", "L"]) & O.odds_a.notna() & O.bet_a.notna()].copy()
    da, db_ = am_to_dec(O.odds_a), am_to_dec(O.odds_b)
    O["mkt"] = (1 / da) / (1 / da + 1 / db_)
    O["pf"] = apply_stacker(b["stacker"], O.mkt, O.p_model)
    O["y"] = (O.result_a == "W").astype(int)
    O["da"], O["db"] = am_to_dec(O.bet_a), am_to_dec(O.bet_b)
    O["date"], O["event"] = pd.to_datetime(O.event_date), O.event_id
    O["pick"] = np.where(O.pf >= O.mkt, O.a, O.b)
    return O, b["trained_until"]


def history_frame() -> pd.DataFrame:
    W = pd.read_csv(REPORT_DIR / "backtest_with_odds.csv", parse_dates=["date"]).dropna(subset=["mm"])
    W = W[W.y.isin([0, 1])].copy()
    W["pf"], W["mkt"], W["event"] = W.mm, W.mkt_p, W.date.dt.date.astype(str)
    W["da"], W["db"] = am_to_dec(W.odds_a), am_to_dec(W.odds_b)
    return W


def main() -> int:
    con = db.connect()
    R, trained = recent_frame(con)
    H = history_frame()
    rules = ["huidig", "3-per-event", "3-per-event plat"]
    names = {"huidig": "Huidig (edge ≥ 3%, ¼ Kelly, max 2%)", "3-per-event": "Elk event 3 bets, 1-3% (meer bij meer edge)",
             "3-per-event plat": "Elk event 3 bets, altijd 1%"}
    ll = lambda d, c: float(-(d.y * np.log(d[c].clip(1e-4, 1 - 1e-4)) + (1 - d.y) * np.log(1 - d[c].clip(1e-4, 1 - 1e-4))).mean())
    lines = [f"# Backtest recente events ({R.date.min():%d %b} - {R.date.max():%d %b %Y}) en 'elk event 3 bets'", "",
             f"Model getraind t/m {trained}; deze {R.event.nunique()} events ({len(R)} gevechten met odds) zijn nieuw voor het model. "
             "Odds = slotlijnen van BestFightOdds (inzetten tegen de Unibet-slotprijs). Start €1.000.", "",
             "## Voorspellen", "", "| | Log-loss | Goed |", "|---|---|---|"]
    for c, l in [("p_model", "Model alleen"), ("pf", "Model + markt"), ("mkt", "Markt (slotodds)")]:
        lines.append(f"| {l} | {ll(R, c):.4f} | {((R[c] > .5) == (R.y == 1)).mean():.1%} |")
    for title, D in [(f"Afgelopen 2 maanden ({R.event.nunique()} events)", R), ("Ter vergelijking: 2017 - mrt 2026 (grote steekproef, consensus-slotodds)", H)]:
        lines += ["", f"## {title}", "", "| Strategie | Bets | Geraakt | Gem. inzet | Totale inzet | Eindstand | ROI | Max. daling |",
                  "|---|---|---|---|---|---|---|---|"]
        for r in rules:
            s = simulate(D, r)
            lines.append(f"| {names[r]} | {s['bets']} | {s['hit']:.0%} | €{s['avg_stake']:.2f} | €{s['staked']:,.0f} | "
                         f"€{s['bank']:,.0f} | {s['roi']:+.1%} | {s['mdd']:.0%} |")
    lines += ["", "## Per event (afgelopen 2 maanden, huidige regels)", "", "| Event | Gevechten | Bets | Picks |", "|---|---|---|---|"]
    for ev, g in R.sort_values("date").groupby("event", sort=False):
        ed = np.where(g.pf >= g.mkt, g.pf - g.mkt, g.mkt - g.pf)
        pp, dd = np.where(g.pf >= g.mkt, g.pf, 1 - g.pf), np.where(g.pf >= g.mkt, g.da, g.db)
        ok = (ed >= .03) & (pp * dd - 1 > 0)
        lines.append(f"| {g.date.iloc[0]:%d %b} {ev} | {len(g)} | {int(ok.sum())} | "
                     + ", ".join(f"{n} ({'W' if ((y == 1) == (n == a)) else 'V'})" for n, y, a in zip(g.pick[ok], g.y[ok], g.a[ok])) + " |")
    md = "\n".join(lines) + "\n"
    (REPORT_DIR / "recent_backtest.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
