# Conviction Scale

## Mapping

The probability that a thesis plays out within its stated horizon (D-15):

| Conviction | Probability |
|---:|---:|
| 1 | 55% |
| 2 | 62% |
| 3 | 70% |
| 4 | 78% |
| 5 | 87% |

`policy/conviction-scale.yml` is **authoritative for computation** — the Phase 6 Brier
computation reads the YAML, never this prose. This document exists so the mapping is legible and
so a human reviewing calibration has a place to read the reasoning behind it; the numbers must
never drift between the two files (`test_conviction_prose_matches_yaml` enforces this).

A `watchlist/` entry carries a conviction too, but it is never graded — no prediction-ledger row
exists until the security is promoted to `HOLDING`, because grading an opinion nobody acted on
would dilute the calibration signal.

## What each level means

- **1 — Speculative.** A plausible idea with one supporting datapoint. Could easily be wrong;
  held (if at all) at minimal size.
- **2 — Early conviction.** More than one datapoint agrees, but the picture is incomplete or a
  key uncertainty is still open.
- **3 — Base case.** The base case is supported by current filings and I can name what would
  break it. This is the default level for a position with a documented, falsifiable thesis and no
  particular reason for extra confidence or extra doubt.
- **4 — High conviction.** Multiple independent lines of evidence agree (fundamentals, valuation,
  a specific catalyst), and the things that would prove the thesis wrong are well understood and
  currently absent.
- **5 — Very high conviction.** Multiple independent confirmations and the invalidators are
  narrow and specific — there is very little room for the thesis to be quietly wrong without one
  of the named invalidators tripping first.

## Brier score

With an explicit probability per conviction level, a Brier score over graded predictions is
computable retrospectively without re-deciding anything. Each matured prediction's outcome (thesis
played out / did not) is compared against the probability its conviction level implied at the time
the call was made, and the Brier score is the mean squared error between those probabilities and
the {0,1} outcomes. That is the whole purpose of writing these numbers down before any prediction
matures — the scoring rule is fixed in advance and cannot be adjusted in hindsight to flatter a
particular record.

## UNCALIBRATED banner

`reports/scorecard.md` carries the **UNCALIBRATED** banner until **20 graded (matured)
predictions** have accumulated. Below that threshold, hit-rate and Brier numbers are shown for
information only and **must not** be used to adjust this mapping — a sample of a handful of
predictions is not enough evidence to justify moving any of the five probabilities above.

## Calibration review cadence

The first formal calibration review — checking whether the conviction scale is systematically
over- or under-confident — happens after **50 graded predictions**, preferably spanning at least
one year so the sample is not dominated by a single market regime. No engine work is required in
Phase 1; the number is written down now because POL-03 requires the probabilities to be stated in
writing today, before any prediction has matured and before there is any temptation to fit the
scale to a result already known.
