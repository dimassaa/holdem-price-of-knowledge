# Results

> **Phase A skeleton.** No campaign has been run in this repository yet. The
> controller runs `make full` after Phase A and Phase C fills this file with
> the per-experiment numbers and measured timings. Nothing on this page is a
> result.

## Measured timings

Phase A measured the smoke path with `time make smoke`; the manifest records
`timings.campaign_seconds`, `hand_equivalents` and `seconds_per_hand`. The
reference-machine timing table (12 cores, full campaign, sessions, audit,
analysis) is filled from `artifacts/manifest.json` after `make full`.

## Artifact map

| Artifact | Contents |
|---|---|
| `artifacts/summaries/styles.csv` | per-style η, Δ(1−0), Δ(2−1), decision-change rate, gate |
| `artifacts/summaries/contrasts.csv` | every contrast with SE, 95 % CI, Holm p, n |
| `artifacts/summaries/placebo.csv` | pooled TOST gate and per-style diagnostic |
| `artifacts/summaries/mix.csv` | table A/B η and the paired DiD |
| `artifacts/summaries/streets.csv` | Mathematician street profile and bootstrap slope |
| `artifacts/summaries/deals.csv` | every full play and every fork, deal-level |
| `artifacts/summaries/decisions.csv` | comparable and changed decision slots per deal |
| `artifacts/summaries/sessions.csv` | 80 session rows with ruin and early-end flags |
| `artifacts/summaries/robustness.csv` | R1–R7 with agree flags |
| `artifacts/audit.json` | MC-fidelity audit, threshold, pass flag |

## Table 1 — per-style family A

Placeholder for Phase C. Every row will be substituted from `styles.csv`:
η with 95 % CI, Δ(1−0), Δ(2−1), decision-change rate with its clustered
interval, and the negative-control flag.

## Table 2 — family C (table mix)

Placeholder for Phase C, from `mix.csv`.

## Table 3 — exploratory street profile

Placeholder for Phase C, from `streets.csv`; Mathematician only, common
river-reaching population, no slope claim from the nested rows.

## Table 4 — placebo and noise floor

Placeholder for Phase C, from `placebo.csv`; pooled TOST at m = 0.06.
