# holdem-price-of-knowledge

**Question.** In 6-max pot-limit Hold'em played by six fixed non-deceptive policies, what is
the win-rate value, in bb/hand, of revealing 0, 1 or 2 hole cards of one opponent to one focal
seat — per policy — and does it depend on the opponent mix?

**Repository description.** What one or two revealed hole cards are worth per seat policy in
6-max pot-limit Hold'em.

## Headline

Revealing both of one opponent's hole cards to a focal seat was estimated at **+0.091 to
+0.211 bb/hand** across the six fixed policies at the preflop (Tight lowest, Loose highest;
n = 16,200 deals per policy). That range is a descriptive span of six separate point
estimates, not a confidence interval and not a confirmed interval: each policy's own unadjusted
95 % CI excludes zero, but only **Loose** cleared the preregistered H1a ∧ H1b conjunction
(**+0.211 bb/hand, 95 % CI [+0.144, +0.278], n = 16,200**). The Monte Carlo fidelity check R3
disagrees, so the value is reported, not established.

The preregistration froze a resolution of **0.0925 bb/hand** at the pilot σ = 3.1745. The
campaign did not confirm that variance: the pooled standard deviation is 4.27 (per-policy
2.99–5.34), so the primary resolution is the conservative planning figure **0.135 bb/hand** at
σ = 4.64 (family A, Holm m = 12; owner ruling R10). The realised per-policy MDEs are
**0.087–0.156 bb/hand**, widest for Mathematician, so 0.135 is not a guarantee for every policy.
See `docs/results.md` §12.1.

The pooled estimate, **+0.143 bb/hand (95 % CI [+0.117, +0.170], n = 97,200)**, is descriptive
only. It mixes six policies and is never called the value of preflop knowledge.

## Results

| Policy | η = Δ(2−0) (bb/hand) | 95 % CI | n | H1a (1 vs 0) | H1b (2 vs 1) | H1c |
|---|---|---|---|---|---|---|
| Adaptive | +0.097 | [+0.042, +0.154] | 16,200 | pass (p = 0.038) | fail (p = 0.072) | not supported |
| Aggressive | +0.125 | [+0.079, +0.171] | 16,200 | fail (p = 0.341) | pass (p = 0.0012) | not supported |
| Loose | +0.211 | [+0.144, +0.278] | 16,200 | pass (p = 0.0054) | pass (p = 0.0012) | **supported** |
| Mathematician | +0.158 | [+0.073, +0.240] | 16,200 | pass (p = 0.038) | fail (p = 0.125) | not supported |
| Passive | +0.176 | [+0.105, +0.249] | 16,200 | fail (p = 0.341) | pass (p = 0.0012) | not supported |
| Tight | +0.091 | [+0.034, +0.153] | 16,200 | fail (p = 0.341) | pass (p = 0.0088) | not supported |

Family C (does a loose–aggressive table add value?) has no supported contrast: every paired
DiD 95 % CI crosses zero and every Holm p is at least 0.334. The pooled placebo gate passes
TOST equivalence: Δ(P−0) = +0.026 bb/hand (95 % CI [−0.003, +0.055], n = 97,200; margin
±0.06, p_lo < 0.0001, p_hi = 0.0104). Per-decision decision-change rates are 1.13–5.70 %
against a pooled placebo rate of 1.37 %; all six policies pass the mechanical 1 % gate, but the
rate comparison is the honest noise floor, not a significance claim.

| Robustness check | Verdict |
|---|---|
| R1 independent seed split | agree, 12/12 half-sample estimates inside the full-sample CI |
| R2 hurdle summary | agree, 6/6 sign identities; 91.9–98.5 % of deals are exactly zero |
| R3 MC fidelity, 1,600 vs 400 iterations | **disagree** (0.356 vs 0.113 on the 972-deal audit; bound 0.105) |
| R4 mis-specified belief | not run (open; `IMPROVEMENTS.md` #4) |
| R5 200-iteration slot agreement | disagree (0.988 vs the 0.99 rule) |
| R6 semi-bluff ablation | descriptive, no change on 180 deals |
| R7 target-live decomposition | descriptive; live target 0.151–0.378, folded target −0.030 to +0.025 |

## What this is / what it is not

This is a deal-paired measurement of the **value of card knowledge within this no-bluff policy
class**: six fixed policies ported from one upstream engine, no randomized bluffing and no
bet-size deception, with two inherited deterministic semi-bluff branches retained. Every deal
is played in five arms on table A (`k0`, `k1a`, `k1b`, `k2`, placebo) and four on table B, with
three `k = 2` forks from the `k0` snapshot at streets 1–3; the focal seat knows *k* of one
designated opponent's hole cards from the preflop on and nothing else changes.

It is **not** poker profitability, not an equilibrium or solver result, and not the value of
information in poker. The policies do not adapt to being read, there is no randomized bluffing
and no bet-size deception, stacks reset at 100 bb, the game is pot-limit, exactly one opponent
is revealed, and equity is Monte Carlo at 400 iterations. A null or a small number here means
this policy class could not use or pay for the information; it says nothing about a player who
adjusts, about other policies, or about other rule sets. The session arm is a survival
description, not a win rate.

## Reproduce

```sh
make setup     # Python 3.12 environment via uv, editable install with dev extras
make test      # unit, gate, determinism and committed-headline regressions, no campaign
make smoke     # 180 deals, table A, five arms -> artifacts/smoke/ (1 core, <= 3 min)
make full      # 2,700 blocks, both tables, sessions, audit, summaries, figures
make verify    # independent recompute of every estimate and family CI from the committed CSVs
make report    # rebuild figures and reports/*.html from committed summaries
```

| Command | Measured wall time | Notes |
|---|---|---|
| `make test` | 22.7 s | 86 tests; 2 slow gates run separately |
| `make smoke` | 5.7 s of manifest stages | 180 deals, 900 hand-equivalents, 1 worker |
| `make full` | 580.4 s of non-overlapping manifest stages | 97,200 deals, 994,821.55 hand-equivalents, 12 workers |
| `make verify` | 25.2 s | digest, estimates, family CIs, figures, 1-vs-4-worker hashes |
| `make report` | not measured in this run | figures and `reports/index.html` regenerate from the summaries; see `docs/results.md` §12.8 |

The campaign's **0.397 ms per hand-equivalent is 12-worker wall throughput**
(`394.63 × 1000 / 994,821.55`); the **per-core cost is 4.76 ms**
(`394.63 × 12 / 994,821.55`), against the 3.016 ms one-worker calibration. Compare speed-ups
per core: 17.4 / 4.76 ≈ 3.7×, not 17.4 / 0.397 ≈ 44×.

`make full` calibrates cost on both tables first, recomputes the block count by the frozen
rule, records the projection in the manifest, and refuses to start above 40 projected minutes.
The committed run used the frozen 2,700 blocks and master seed 20261129; config digest
`e63a49d0c7caef03`; the preregistration is commit `528490a` with file blob `424e848`.
The manifest records both under distinct keys, `prereg_commit` and `prereg_blob`, and its
commands are repository-relative; see `docs/results.md` §12.11–§12.12.

## Artifacts

| Path | Contents |
|---|---|
| `artifacts/manifest.json` | digest, seed, versions, commands, stage timings, row counts |
| `artifacts/summaries/styles.csv` | per-policy η, Δ(1−0), Δ(2−1), decision-change rate, gate |
| `artifacts/summaries/contrasts.csv` | every family A/C contrast with SE, 95 % CI, Holm p, n |
| `artifacts/summaries/placebo.csv` | pooled TOST gate and per-policy diagnostics |
| `artifacts/summaries/mix.csv` | table A/B η and the paired DiD |
| `artifacts/summaries/streets.csv` | Mathematician street profile and bootstrap slope |
| `artifacts/summaries/deals.csv.gz` | every full play and every fork, deal-level |
| `artifacts/summaries/decisions.csv.gz` | comparable and changed decision slots per deal |
| `artifacts/summaries/sessions.csv` | 80 rows, 40 paired 500-hand sessions |
| `artifacts/summaries/robustness.csv` | R1–R7 with agree flags |
| `artifacts/figures/fig01..fig07*.png` | 300 dpi figures used by the article |
| `reports/index.html` | static report generated from the summaries |
| `reports/scenario-browser.html` | twelve precomputed scenarios under k = 0, 1, 2 |

The two per-deal tables are committed as deterministic gzip (fixed level, `mtime = 0`), so a
checkout is about 7 MB instead of 88 MB; the decompressed bytes are identical to the campaign
output. `artifacts/manifest.json` records each table's decompressed SHA-256 and byte count under
`summary_sha256`, and every reader accepts either the `.csv` or the `.csv.gz` suffix.

## Limitations

1. **The Monte Carlo fidelity gate fails.** On the 972-deal audit subsample the 1,600-iteration
   estimate is 0.356 bb/hand against 0.113 at 400, a difference above the preregistered
   0.5-SE bound; the 200-iteration slot check also misses its 0.99 rule. The audit's
   decision-agreement check passes (0.990 against a threshold of 0.982), but the effect
   magnitude is not robust to the MC budget, so no effect is claimed as established.
2. **The policy class barely moves.** Decision-change rates are 1.13–5.70 % against a pooled
   placebo rate of 1.37 %; Mathematician's own placebo rate is 3.70 %. A positive estimate is
   what these six policies did with the cards, not what the cards are worth to a player.
3. **The scope is fixed.** One revealed opponent, six fixed non-adaptive policies, 100 bb
   resets, pot-limit, no rake, no action-based belief updating, 400 MC iterations. Nothing
   generalizes to other policies, stack depths, betting structures, or poker profitability.

## Links

- [ARTICLE.md](ARTICLE.md) — mini-paper with the full argument and threats to validity.
- [docs/preregistration.md](docs/preregistration.md) — frozen hypotheses, sizing rule, tests.
- [docs/results.md](docs/results.md) — every number, experiment, timing and deviation.
- [docs/method.md](docs/method.md) — rules, model, and every simplification with its cost.
- [LICENSE](LICENSE) — MIT, Copyright (c) 2026 DimAss. Engine ported from
  [dimassaa/texas-holdem-battle](https://github.com/dimassaa/texas-holdem-battle) at `67c94d9`;
  see [NOTICE](NOTICE).
