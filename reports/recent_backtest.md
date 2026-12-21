# Backtest recente events (24 Oct - 12 Dec 2026) en 'elk event 3 bets'

Model getraind t/m 2026-08-08; deze 7 events (73 gevechten met odds) zijn nieuw voor het model. Odds = slotlijnen van BestFightOdds (inzetten tegen de Unibet-slotprijs). Start €1.000.

## Voorspellen

| | Log-loss | Goed |
|---|---|---|
| Model alleen | 0.6786 | 56.2% |
| Model + markt | 0.6906 | 63.0% |
| Markt (slotodds) | 0.6852 | 65.8% |

## Afgelopen 2 maanden (7 events)

| Strategie | Bets | Geraakt | Gem. inzet | Totale inzet | Eindstand | ROI | Max. daling |
|---|---|---|---|---|---|---|---|
| Huidig (edge ≥ 3%, ¼ Kelly, max 2%) | 15 | 67% | €6.05 | €91 | €989 | -12.1% | 2% |
| Elk event 3 bets, 1-3% (meer bij meer edge) | 21 | 57% | €10.07 | €211 | €962 | -18.1% | 5% |
| Elk event 3 bets, altijd 1% | 21 | 57% | €9.73 | €204 | €960 | -19.8% | 5% |

## Ter vergelijking: 2017 - mrt 2026 (grote steekproef, consensus-slotodds)

| Strategie | Bets | Geraakt | Gem. inzet | Totale inzet | Eindstand | ROI | Max. daling |
|---|---|---|---|---|---|---|---|
| Huidig (edge ≥ 3%, ¼ Kelly, max 2%) | 1277 | 64% | €8.46 | €10,805 | €955 | -0.4% | 41% |
| Elk event 3 bets, 1-3% (meer bij meer edge) | 1139 | 60% | €10.29 | €11,721 | €675 | -2.8% | 61% |
| Elk event 3 bets, altijd 1% | 1139 | 60% | €7.19 | €8,192 | €730 | -3.3% | 45% |

## Per event (afgelopen 2 maanden, huidige regels)

| Event | Gevechten | Bets | Picks |
|---|---|---|---|
| 24 Oct wiki-bcf04e4dab8f9e | 11 | 0 |  |
| 31 Oct wiki-601272b3a47d42 | 9 | 3 | Francis Marshall (V), Jacobe Smith (W), Luana Santos (W) |
| 07 Nov wiki-d17bc3607445aa | 10 | 3 | Elijah Smith (W), Keiichiro Nakamura (V), Mantas Kondratavičius (V) |
| 14 Nov wiki-418d1988af15d2 | 10 | 2 | Melquizael Costa (W), Donte Johnson (V) |
| 21 Nov wiki-6f47164d513603 | 12 | 3 | Diyar Nurgozhay (W), Dom Mar Fan (W), Ikram Aliskerov (W) |
| 05 Dec wiki-563f505632e95d | 10 | 0 |  |
| 12 Dec wiki-3c71b6832582dc | 11 | 4 | Shanelle Dyer (V), Brandon Moreno (W), Cody Haddon (W), Roque Conceição (W) |
