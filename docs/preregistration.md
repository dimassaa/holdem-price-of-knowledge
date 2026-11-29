# Pre-registration — holdem-price-of-knowledge

**Status: frozen before the final campaign.** Committed before `make full`.
The manifest records this file's commit SHA (`prereg_commit`).

Date frozen: 2026-11-30. Master seed: **20261129**. Config digest for the
full design (2,700 blocks, tables A and B, 400 MC iterations):
**e63a49d0c7caef03**. The digest is recomputed by `make verify`.

## 1. Question

In 6-max pot-limit Hold'em played by six fixed non-deceptive policies, what is
the win-rate value, in bb/hand, of revealing 0, 1 or 2 hole cards of one
designated opponent to one focal seat, per policy, and does it depend on the
opponent mix? The unit is the deal; every treatment is played on every deal.

## 2. Hypotheses and decision rules

Δ is in bb/hand for the focal seat, paired on deal; intervals are 95 %
percentile bootstrap over deals; confirmatory contrasts are at *t* = 0
(preflop) on table A.

| ID | Statement | Statistic | Direction | Decision rule | Family |
|---|---|---|---|---|---|
| H1a_s | One revealed card beats none, style *s* | Δ(1−0)_s | > 0 | Holm-adjusted p ≤ 0.05 | A (m = 12) |
| H1b_s | The second card beats the first, style *s* | Δ(2−1)_s | > 0 | Holm-adjusted p ≤ 0.05 | A (m = 12) |
| H1c_s | Per-style headline η_s > 0 | η_s = Δ(1−0)_s + Δ(2−1)_s | > 0 | supported iff H1a_s and H1b_s are; no extra test | derived |
| H3_s | Value is larger against a loose–aggressive table | DiD_s = η_s\|B − η_s\|A | > 0 | Holm-adjusted p ≤ 0.05 | C (m = 6) |
| H4 | Five equity-blind styles act identically preflop in every arm | per-deal preflop actions, k = 2 vs k = 0 | identical | exact equality; any differing decision voids the campaign | D (gate) |
| P | Sham reveal of an already-known card changes nothing | Δ(P−0), pooled over table-A deals | = 0 | TOST at α = 0.025 per side, margin 0.06 bb/hand; 95 % CI inside ±0.06 | G (gate) |
| H2 | Street profile, Mathematician, river-reaching | Δ_t | exploratory | no test, no rule; CI and n reported | X |
| H5 | Per-style ordering follows equity use | ranking of η_s | — | descriptive only | E |

Only families A and C decide anything. H4 and P are validity gates: either
failing voids the campaign, and the defect is reported rather than worked
around. A null result is a valid result.

**Decision-change gate.** A style whose per-decision change rate is below
**1 %** is a *negative control*: its η_s may not be cited as evidence of a
nonzero or zero value, and it is greyed and labelled in every figure. The rule
is mechanical and never shrinks the Holm family.

**Noise floor.** η_s is attributed to information only if the rate is ≥ 1 %
and |η_s| exceeds **0.06 bb/hand**, a constant frozen here, not a realised CI.

## 3. Estimands and metrics

* Per-deal focal net: `(stack_after − stack_before)/bb`, stacks reset to 200
  chips = 100 bb each hand.
* Δ(k−k′)|t,T: mean over deals of `net_k − net_k′`, both arms at street *t*,
  table T.
* η_s = Δ(2−0)_s at t = 0, table A.
* DiD_s = η_s|B − η_s|A, paired within deal.
* Decision-change rate: per-decision proportion on identical states
  `(deal, street, acting seat, sorted board, pot, to_call, live bitmap,
  sorted own hole)`, intersection taken per deal, repeated state counted once
  at first occurrence; deal-clustered bootstrap interval.
* Instrument strength: mean |equity_informed − equity_control| at matched
  states, per k and street.
* Session net: `(final_stack − 200)/bb` over up to 500 hands; a seat below
  2 chips is frozen and reports its frozen stack; ruin rate and early-end rate
  are reported.
* Proportions carry Wilson intervals; Δ is also printed in bb/100.

## 4. Design and pairing

`j = d mod 36`, `block = d // 36`, `focal = j mod 6`,
`button = (j//6 + focal) mod 6`; every (focal seat, button) pair occurs once
per block and focal position is a function of the block only. Designated
opponent `g = (f + 1 + (r mod 5)) mod 6`, `r` from `subseed(seed,2,d)`.

Arms per deal: table A `k0, k1a, k1b, k2, placebo`; table B
`k0, k1a, k1b, k2`; k = 2 forks at streets 1–3 from the k = 0 snapshot. All
arms share the deck, button, focal seat, designated opponent and every
pre-reveal action; equity seeds are content-keyed, so identical states share
uniform keys across arms. `decision_ordinal` is not used.

Randomization: the uniform deck plus the cyclic seat/button schedule — a
randomized complete block design with block = deal. Unit of analysis: the deal.

## 5. Sample size, power and resolution

The planning rule is frozen from the spec's arithmetic: 2,700 s, 12 cores,
40 % overhead, 17.4 ms per played hand, 11.20 hand-equivalents per deal,
1 % audit at 4× cost, 756 core-s reserve. It yields **2,700 blocks =
97,200 deals**, **16,200 deals per style**, 2,700 per (style, button) cell.

Pilot: 2,160 deals, table A, seven arms (k0, k1a, k1b, k2 at the preflop and
the k = 2 forks at streets 1–3), 400 iterations, seed 20261129. Measured
per-deal contrast sds:

| Contrast | sd (bb) |
|---|---|
| Δ(2−0) | 3.1745 |
| Δ(1a−0) | 3.1693 |
| Δ(1b−0) | 3.0212 |
| Δ(2−1) | 2.0931 |

Measured planning σ̂ = **3.1745** (max of the four). This is **−31.6 %** from
the spec's reference 4.64, outside the ±25 % reproduction band; per spec §4.3
the sizing rule is applied with the new σ̂ and the preregistration freezes
after this measurement. The block count is unchanged at 2,700 (it is set by
cost, not σ); the resolution improves.

```
z_A = 2.865260, z_80 = 0.841621
MDE_planning (σ = 4.64)  = (z_A+z_80) × 4.64/√16,200 = 0.135
MDE_frozen   (σ = 3.1745)= (z_A+z_80) × 3.1745/√16,200 = 0.0925
MDE_fallback (n = 4,050) = (z_A+z_80) × 3.1745/√4,050 = 0.1849
MDE_optimistic (σ = 3.8) = 0.1107  (quoted only as the optimistic bound)
```

**Frozen resolution sentence.** "A policy whose measured effect is below
**0.0925 bb/hand** is not distinguished from zero by this design at the
re-measured contrast σ = 3.1745; at the spec's planning σ = 4.64 the same
design would resolve 0.135 bb/hand." If the §4.7 Monte Carlo fallback
applies, the figure is **0.1849 bb/hand** (0.270 at the planning σ).

**Kill criterion.** If σ̂_max > 6.5 bb (or ≥ 6.5 under the implementation's
inclusive flag), family A is labelled underpowered before the campaign and
the deliverable is the engine plus gate evidence. Measured σ̂ = 3.17, so it
does not trigger.

**Placebo margin.** m = 0.06 bb/hand; at the planning σ the false-void rate is
3.8 %; since 4.64 overstates the placebo's own sd, 3.8 % is an upper bound.

**MC audit threshold.** Pilot slot agreement at 400 vs 1,600 iterations:
**0.99159** over 1,308 auditable slots (216 deals). The threshold is
`min(0.99, 0.99159 − 0.01) = **0.98159**`, floor 0.90, frozen here. The audit
sample is 1 % of deals (972, `d mod 100 == 0`), re-run at 1,600 and 200
iterations.

## 6. Tests and multiplicity

* Family A: 12 exact sign-flip permutation tests (10,000 sign vectors),
  Holm m = 12, two-sided threshold.
* Family C: 6 sign-flip tests, Holm m = 6.
* Intervals: percentile bootstrap over deals, 10,000 resamples, deal indices
  resampled so all arms move together, seed `subseed(seed,4)`.
* Placebo: TOST at α = 0.025 per one-sided test, margin 0.06, pooled over all
  table-A deals; per-style values are descriptive diagnostics with no gate.
* Proportions: Wilson score z = 1.959964, no continuity correction.
* Paired binary: McNemar exact where used.
* No bare p-value is reported anywhere; intervals are unadjusted and labelled
  as such when the Holm decision is quoted.

## 7. Stopping rule

Exactly **B = 2,700 blocks** from this frozen rule. No interim look, no
extension, no early stop. Permitted deviations, each timestamped before the
final run: the §4.7 MC substitution (1,600 iterations, n/4 = 24,300 deals) and
the `make full` budget reduction if the measured cost forces it (it recomputes
B and refuses above 40 projected minutes). No other change to n is allowed.

## 8. Exclusion rules

None. Every dealt hand is analysed intention-to-treat: a focal seat that folds
preflop contributes a delta of 0 and stays in the denominator. For t ≥ 1 only
deals reaching street t enter that stratum, and reaching it is
pre-treatment-determined. A reveal at the river when already all-in is played,
delta 0, no censoring. Ties pay fractional shares; equality tests use
`abs = 1e-12`. A fork row exists only for a street the k = 0 arm reached; the
missing rows are absent records, never imputed.

## 9. Robustness battery

| ID | Check | Agree rule | Gate |
|---|---|---|---|
| R1 | Independent seed split: even vs odd block halves | each half inside the full-sample 95 % CI | gate |
| R2 | Hurdle summary P(non-zero), E[Δ\|non-zero] | mean's sign equals sign of the product | gate |
| R3 | MC fidelity: 1,600 vs 400 iterations | \|difference\| ≤ 0.5 × SE | gate |
| R4 | Mis-specified-belief sensitivity (K kept in pool) | no rule; upper bound on conditioning-only effect | evidence |
| R5 | Alternative MC budget: 200 iterations | slot agreement ≥ 99 % | evidence |
| R6 | Semi-bluff ablation, 180 deals | descriptive | evidence |
| R7 | Δ split by target_live; instrument strength | reported, no rule | evidence |

If R1–R3 disagree, the article reports the disagreement and claims nothing
beyond it.

## 10. Documentation rules fixed before the run

No headline constant is typed into README or the article: every number is
substituted from `artifacts/summaries/`, and
`test_every_headline_number_in_docs_traces_to_summary` fails if one does not.
A smoke number never appears as a result. Negative-control styles are greyed
and labelled. "No randomized bluffing and no bet-size deception; two
deterministic semi-bluff branches retained" is the only bluff sentence used.

## 11. Deviations recorded at freeze time

1. **σ re-measurement.** The repo pilot measured σ̂ = 3.1745, −31.6 % from the
   spec's 4.64. The spec's §4.3 says to apply the rule with the new σ̂; the
   frozen resolution is therefore 0.0925, with 0.135 retained as the planning
   figure. This is a substantive change from the spec's mandatory 0.135
   sentence and is reported in the Phase A report and in `IMPROVEMENTS.md`.
2. **Fork row count.** The spec's 15 rows / 11.20 hand-equivalents per deal
   assumes every hand reaches the river. A fork can only exist when the
   control reached the street, so `deals.csv` carries nine full rows and up
   to six forks (pilot: 11,682 rows, not 15,120). Cost is over-estimated,
   never under-recorded.
3. **R4** (mis-specified belief) is registered as evidence but the leaky-pool
   sampler is not implemented in Phase A; `robustness.csv` marks it
   `not_run` and `IMPROVEMENTS.md` tracks it.
