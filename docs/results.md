# Results

All numbers below come from the committed artifacts of one full campaign. The traceability
table in §11 names the source column for each headline value; nothing here is typed from a
pilot or a smoke run. A smoke number appears only in the timing table, never as a result.

## 1. Provenance

| Item | Value |
|---|---|
| Repository commit at run start | `95fb5e50b7413115021478fd41f00ce445252084` |
| Artifacts committed in | `2581a75` (perf: run the full campaign on all cores) |
| Preregistration commit (manifest `prereg_commit`) | `528490aa7389f133e497aab54acc70314444753e` |
| Preregistration file blob (manifest `prereg_blob`) | `424e8484d02e38f27cd489429e464b460cbbb536` |
| Config digest | `e63a49d0c7caef03` |
| Master seed | `20261129` |
| Python / numpy | 3.12.14 / 2.5.5 |
| Machine | 12 cores, Linux, no root, no network at run time |
| Campaign command | `scripts/run_campaign.py --full --workers 12 --out artifacts` |
| Deals / blocks | 97,200 / 2,700 |
| Deal rows | 1,190,787 |
| Hand-equivalents | 994,821.55 |
| Campaign wall throughput | 0.397 ms per hand-equivalent at 12 workers |
| Campaign per-core cost | 4.76 ms per hand-equivalent (`394.63 × 12 / 994,821.55`) |
| Preflop table | `artifacts/preflop_equity.npz`, sha256 `25383f7a…62e102` |

## 2. Experiment log

Every experiment is listed with its command, seed, sample size, measured wall time and output.
"n/r" means the run did not record that stage separately; the surrounding measured total is
given instead.

| # | Experiment | Command | Seed | n | Wall | Output |
|---|---|---|---|---|---|---|
| E1 | Pilot variances and audit threshold | `python scripts/run_pilot.py --deals 2160 --seed 20261129` | 20261129 | 2,160 deals, 7 arms, 11,682 rows | not recorded in the artifact (Phase A log: ≈8 min) | `summaries/pilot.csv`, `pilot.json` |
| E2 | Cost calibration | inside `make full` | 20261129 | 180 deals, both tables, 1,854.15 he | 5.59 s (1 worker) | `manifest.json` → `timings.calibration` |
| E3 | Primary campaign | `make full` | 20261129 | 2,700 blocks, 97,200 deals, 1,190,787 rows | 394.63 s (12 workers) | `summaries/deals.csv.gz`, `decisions.csv.gz`, `manifest.json` |
| E4 | Session arm | inside `make full` | 20261129 | 40 pairs × 500 hands × 2 arms = 40,000 hands | 15.33 s | `summaries/sessions.csv` (80 rows) |
| E5 | MC audit | inside `make full` | 20261129 | 972 deals at 400 / 1,600 / 200 iterations | 49.52 s | `summaries/audit.json`, `robustness.csv` |
| E6 | Semi-bluff ablation | inside `make full` | 20261129 | 180 deals | 7.14 s | `robustness.csv` row R6 |
| E7 | Summaries and bootstrap | inside `make full` | 20261129 | 36 contrasts, 10,000 resamples | 79.60 s | all `summaries/*.csv` |
| E8 | Report and figures | inside `make full` | — | 7 figures, 2 HTML pages | not measured (see §12.8) | `artifacts/figures/*.png`, `reports/*.html` |
| E9 | Smoke path | `make smoke` | 20261129 | 180 deals, table A, 900 he | 5.7 s of stages | `artifacts/smoke/` |
| E10 | CI verification | `python scripts/run_campaign.py --blocks 5 --workers 1 --tables A --out artifacts/ci/` | 20261129 | 5 blocks, 1,188 rows, 1,008.2 he | 35.6 s campaign + 7.3 s analysis | `artifacts/ci/` |
| E11 | Test and verifier gates | `make test`; `make verify` | — | 88 tests (86 run, 2 slow); digest, estimates, CIs, figures, worker hashes | 22.7 s; 25.2 s | test output; `verify OK` |

The non-overlapping manifest stages sum to 580.4 s: calibration 5.59 + campaign 394.63 + sessions 15.33 + write rows 13.68 + analysis
137.25 + write bundle 13.89. `analysis_seconds` contains `summaries_seconds`, `audit_seconds`
and `ablation_seconds` (79.60 + 49.52 + 7.14 = 136.26, close to 137.25), so those three must not
be added again.

## 3. Measured stage timings

| Stage | Seconds | Notes |
|---|---|---|
| Calibration (180 deals, 1 worker) | 5.59 | 3.016 ms per hand-equivalent, a per-core figure; recomputed `B = 15,579`, but the frozen stopping rule caps at 2,700 |
| Campaign (97,200 deals, 12 workers) | 394.63 | 0.397 ms wall per hand-equivalent; 4.76 ms per hand-equivalent per core; 994,821.55 hand-equivalents |
| Sessions (40 pairs × 500) | 15.33 | 80 rows |
| Write `deals.csv.gz` and `decisions.csv.gz` | 13.68 | 1,190,787 + 486,000 rows |
| Analysis total | 137.25 | includes the three rows below |
| — Summaries and bootstrap | 79.60 | 10,000 resamples |
| — MC audit (972 deals) | 49.52 | 1,600 and 200 iterations against 400 |
| — Ablation (180 deals) | 7.14 | R6 |
| Write summary bundle | 13.89 | all CSVs, JSON and manifest |
| Report and figures | not measured | see §12.8; manifest has `report_seconds: null` with the reason |
| **Non-overlapping sum** | **580.37** | excludes the report stage |

The calibration field `projected_minutes = 39.78` is the projection for its own recomputed
15,579 blocks, not for the 2,700 blocks actually run; the chosen count is recorded separately as
`n_blocks_chosen = 2700`. The campaign finished in 6.6 min of stage time, far inside the 45-min
cap. Its 394.63 s at 12 workers is **0.397 ms of wall time** per hand-equivalent
(`394,630 / 994,821.55`); the **per-core cost is 4.76 ms** (`394.63 × 12 / 994,821.55`), against
3.016 ms in the one-worker calibration and the 17.4 ms planning figure. The wall number is
throughput, not per-core cost: the 12-worker wall speed-up over one worker is
3.016 / 0.397 ≈ 7.6×, not 12×, and 0.397 ms must never be compared with a per-core number.
Per-core, the campaign is 17.4 / 4.76 ≈ 3.7× cheaper than the planning estimate.

## 4. Family A — per-policy headline

Table A, street 0 (preflop), per-deal paired deltas, unadjusted 95 % percentile-bootstrap
intervals over 16,200 deals per policy. Holm `p` is the adjusted value from the exact sign-flip
test in family A (m = 12). H1c is supported iff both H1a and H1b clear Holm; no extra test.

| Policy | η | η CI | Δ(1−0) | Δ(1−0) CI | Δ(2−1) | Δ(2−1) CI | rate | rate CI | H1a p | H1b p | H1c |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Adaptive | +0.0971 | [+0.0415, +0.1539] | +0.0468 | [+0.0097, +0.0853] | +0.0504 | [+0.0058, +0.0958] | 1.13 % | [1.01, 1.26] | 0.0385 | 0.0720 | not supported |
| Aggressive | +0.1250 | [+0.0790, +0.1710] | +0.0187 | [−0.0187, +0.0555] | +0.1063 | [+0.0719, +0.1416] | 1.54 % | [1.39, 1.68] | 0.3408 | 0.0012 | not supported |
| Loose | +0.2113 | [+0.1437, +0.2781] | +0.0808 | [+0.0337, +0.1291] | +0.1306 | [+0.0829, +0.1787] | 2.40 % | [2.24, 2.56] | 0.0054 | 0.0012 | **supported** |
| Mathematician | +0.1575 | [+0.0726, +0.2399] | +0.0888 | [+0.0219, +0.1542] | +0.0687 | [−0.0031, +0.1379] | 5.70 % | [5.41, 5.99] | 0.0385 | 0.1252 | not supported |
| Passive | +0.1756 | [+0.1053, +0.2487] | +0.0251 | [−0.0213, +0.0731] | +0.1505 | [+0.0909, +0.2118] | 1.97 % | [1.81, 2.13] | 0.3408 | 0.0012 | not supported |
| Tight | +0.0912 | [+0.0338, +0.1530] | +0.0273 | [−0.0128, +0.0743] | +0.0639 | [+0.0199, +0.1070] | 1.54 % | [1.37, 1.71] | 0.3408 | 0.0088 | not supported |

All six η intervals exclude zero, but only Loose passes the preregistered conjunction. The
+0.091 to +0.211 span is the range of six separate policy point estimates, not a confidence
interval and not a confirmed interval; the policy-specific intervals are the ones in the table.
The primary resolution is 0.135 bb/hand at the planning σ = 4.64; the preregistration froze
0.0925 at the pilot σ = 3.1745, and the realised per-policy MDEs span 0.087–0.156 bb/hand
(§12.1). The confirmatory claim is therefore limited to Loose; the other five rows are measured
estimates.
Tight's η is below the primary resolution (its own realised MDE is 0.113 bb/hand) and its H1a
test fails, so it is not a small established effect. Mathematician's +0.158 sits at its own
realised MDE of 0.156 bb/hand, and its H1b test fails. H5 is descriptive and is not supported by
the ordering: Loose is largest, Mathematician third, Adaptive fifth, while Mathematician has the
largest decision-change rate.

## 5. Pooled estimate (descriptive)

| Scope | η | 95 % CI | n | Status |
|---|---|---|---|---|
| Pooled Δ(2−0), table A, preflop | +0.1430 | [+0.1167, +0.1703] | 97,200 | descriptive only |

The pooled number is a deal-weighted mixture. Five policies never read equity before the flop,
so their preflop actions are identical across arms (H4); the preflop decision component of the
pooled estimate is Mathematician's. Their whole-hand deltas are nonzero because the reveal
persists after the flop. The pooled value is never called the value of preflop knowledge and is
not the headline.

## 6. Family C — opponent mix

Paired within deal, table B minus table A, Holm over six tests.

| Policy | η table A | η table B | DiD | DiD 95 % CI | Holm p | Informative |
|---|---|---|---|---|---|---|
| Adaptive | +0.0971 | +0.1087 | +0.0115 | [−0.0633, +0.0862] | 1.000 | yes |
| Aggressive | +0.1250 | +0.1628 | +0.0378 | [−0.0284, +0.1052] | 0.696 | yes |
| Loose | +0.2113 | +0.3143 | +0.1030 | [−0.0262, +0.2283] | 0.334 | yes |
| Mathematician | +0.1575 | +0.1547 | −0.0028 | [−0.1160, +0.1124] | 1.000 | yes |
| Passive | +0.1756 | +0.2021 | +0.0265 | [−0.0977, +0.1489] | 1.000 | yes |
| Tight | +0.0912 | +0.1197 | +0.0285 | [−0.0601, +0.1148] | 1.000 | yes |

No DiD interval excludes zero and no Holm p is below 0.05. The table-B point estimates are
higher for five of six policies, but the paired design does not distinguish the mix effect from
zero. H3 is not supported.

## 7. Exploratory street profile (H2)

Mathematician only, on the common population of deals that reach the river in the k = 0 arm
(n = 6,906). The nested row is shown for provenance and is not comparable to the common rungs.

| Reveal street | Population | Δ(2−0) | 95 % CI | n |
|---|---|---|---|---|
| 0 (preflop) | common | +0.3708 | [+0.1841, +0.5533] | 6,906 |
| 1 (flop) | common | +0.2354 | [+0.1606, +0.3121] | 6,906 |
| 2 (turn) | common | +0.1505 | [+0.0973, +0.2045] | 6,906 |
| 3 (river) | common | +0.0616 | [+0.0332, +0.0922] | 6,906 |
| slope, per street | common | −0.1014 | [−0.1563, −0.0448] | 6,906 |
| 0 (preflop) | nested | +0.1575 | [+0.0726, +0.2399] | 16,200 |

The slope is negative, the information-dominance direction: information held over more remaining
decision points is worth no less. This is exploratory, one policy, and no test or decision rule
attaches to it. For the five equity-blind policies, the preflop and flop rungs are identical by
construction because their preflop actions are identical across the two arms; the profile is not
a cross-policy ladder. No analytic slope standard error is used; the interval is the bootstrap
over the common population.

## 8. Placebo, noise floor and decision-change rates

Pooled TOST gate on Δ(P−0), α = 0.025 per one-sided test, margin 0.06 bb/hand:

| Scope | Δ(P−0) | 95 % CI | rate | p_lo | p_hi | Equivalent | n |
|---|---|---|---|---|---|---|---|
| all | +0.0264 | [−0.0026, +0.0548] | 1.37 % | < 0.0001 | 0.0104 | yes | 97,200 |
| Adaptive | +0.0656 | [+0.0019, +0.1320] | 0.70 % | 0.0001 | 0.5632 | diagnostic | 16,200 |
| Aggressive | +0.0183 | [−0.0556, +0.0929] | 0.87 % | 0.0193 | 0.1367 | diagnostic | 16,200 |
| Loose | −0.0198 | [−0.0904, +0.0484] | 1.27 % | 0.1347 | 0.0108 | diagnostic | 16,200 |
| Mathematician | +0.0153 | [−0.0589, +0.0907] | 3.70 % | 0.0234 | 0.1243 | diagnostic | 16,200 |
| Passive | +0.0692 | [−0.0076, +0.1475] | 0.77 % | 0.0009 | 0.5843 | diagnostic | 16,200 |
| Tight | +0.0096 | [−0.0464, +0.0669] | 0.72 % | 0.0077 | 0.0409 | diagnostic | 16,200 |

The pooled interval lies inside ±0.06 and both one-sided tests reject, so the gate passes.
Per-policy placebo values are diagnostics with no gate; Adaptive's +0.0656 has an interval just
above zero and sits at the margin, which matters when reading its 1.13 % treatment rate.

Decision-change rates are per-decision proportions on identical states, k = 2 versus k = 0,
with 95 % deal-clustered bootstrap intervals. The pooled placebo rate is the chance-level
reference: 1.37 %. All six policies clear the mechanical 1 % gate, but Adaptive (1.13 %) is
below the pooled placebo rate, and Mathematician's own placebo rate (3.70 %) is two-thirds of
its treatment rate (5.70 %). The gate was fixed before the run and was not moved.

## 9. Robustness battery

| ID | Check | Verdict | Evidence |
|---|---|---|---|
| R1 | Independent seed split | agree | 12/12 half-sample η estimates lie inside the full-sample 95 % CI |
| R2 | Hurdle summary | agree | 6/6 sign identities; P(non-zero) 1.55–8.12 %, E[Δ \| non-zero] 1.94–6.27 bb |
| R3 | MC fidelity, 1,600 vs 400 | **disagree** | audit Δ = 0.3560 vs 0.1132; difference 0.2428 > 0.5 × SE₄₀₀ = 0.1048 |
| R4 | Mis-specified belief | not run | sampler not implemented; `IMPROVEMENTS.md` #4 |
| R5 | 200-iteration slot agreement | disagree | 0.98784 < 0.99 |
| R6 | Semi-bluff ablation | descriptive | with = −0.122222, without = −0.122222 on 180 deals |
| R7 | Target-live split | descriptive | live target +0.151 to +0.378; folded target −0.030 to +0.025 |

The audit's own agreement gate passes: 0.98994 at 1,600 iterations against the pilot-derived
threshold 0.98159, over 972 deals. That is a decision-slot agreement statistic, not the R3
contrast-stability rule; the two verdicts are consistent and must be reported separately.

The preregistration says that if R1–R3 disagree, the article reports the disagreement and claims
nothing beyond it. R3 disagrees. The family-A decision for Loose is therefore reported as
supported at the preregistered 400-iteration budget, but it is not converted into an established
price. R5's failure points the same way: the 400-iteration budget is marginal.

## 10. Session arm (descriptive, not the headline)

40 independent pairs, 500 hands each, stacks persistent, a seat below 2 chips frozen. All 80
sessions played 500 hands (no early end). The paired net is:

| Quantity | Value |
|---|---|
| Pairs | 40 |
| Mean k = 0 session net | −21.43 bb |
| Mean k = 2 session net | +15.19 bb |
| Mean paired Δ(k2−k0) | +36.62 bb |
| Standard error of the paired Δ | 13.10 bb |
| Ruin, k = 0 / k = 2 | 16 / 40 vs 11 / 40 |
| Early end | 0 / 80 |

Reproduce the aggregates from the committed rows:

```sh
.venv/bin/python -c "import csv,statistics as s; r=list(csv.DictReader(open('artifacts/summaries/sessions.csv'))); p={}; [p.setdefault(int(x['pair']),{}).setdefault(x['arm'],x) for x in r]; d=[float(v['k2']['net_bb'])-float(v['k0']['net_bb']) for v in p.values()]; print(len(d), round(sum(d)/len(d),3), round(s.stdev(d)/len(d)**0.5,3), sum(int(x['ruined']) for x in r if x['arm']=='k0'), sum(int(x['ruined']) for x in r if x['arm']=='k2'))"
```

Output: `40 36.619 13.105 16 11`. The session SE is large relative to the effect, the focal
seat is fixed at seat 0 (Tight), and the estimand is survival, not per-hand win rate. It answers
the upstream question and never enters the headline.

`artifacts/figures/fig06_session.png` plots the session ECDF (80 sessions, 500 hands each, net in
bb; no interval is attached because the arm is descriptive). `artifacts/figures/fig07_equity_shift.png`
is the mechanism figure and the browser's static fallback: belief equity of the focal hand for
k = 0, 1, 2 against the number of opponents still live, an illustrative model curve rather than a
campaign estimate, so it carries no n or interval.

## 11. Traceability

| Reported value | Source | Column / field |
|---|---|---|
| per-policy η, Δ(1−0), Δ(2−1), CIs, rates | `summaries/styles.csv` | `eta_bb`, `delta_1_0_bb`, `delta_2_1_bb`, CI and `rate` columns |
| per-policy Holm p, H1a/H1b | `summaries/contrasts.csv` | `holm_p` for `k1-0` and `k2-1`, family A |
| pooled η +0.1430 | `summaries/contrasts.csv` | `k2-0`, table A, street 0, style `all` |
| family C DiD | `summaries/mix.csv` and `contrasts.csv` | `did`, `did_ci_lo`, `did_ci_hi`, `holm_p` |
| street rungs and slope | `summaries/streets.csv` | `estimate_bb`, `ci_lo`, `ci_hi`, `n_deals` |
| placebo TOST | `summaries/placebo.csv` | `estimate_bb`, `ci_lo`, `ci_hi`, `p_lo`, `p_hi`, `equivalent` |
| decision-change rates | `summaries/styles.csv`, `placebo.csv` | `decision_change_rate`, `rate` |
| R1, R2, R4–R7 | `summaries/robustness.csv` | `check`, `style`, `value`, `agree`, `detail` |
| R3 values and bounds | `summaries/audit.json` | `delta_2_0_1600`, `delta_2_0_400`, `se_400`; bound = 0.5 × `se_400` |
| primary resolution 0.135 bb/hand | `manifest.json` | `timings.calibration.resolution_bb` = 0.1351353957 |
| realised per-policy MDE 0.087–0.156 bb/hand | `summaries/contrasts.csv` | `(2.865260 + 0.841621) × se`, rows `k2-0`, table A, family `descriptive` |
| wall throughput and per-core cost | `manifest.json` | `timings.campaign_seconds`, `hand_equivalents`, `workers`; `394.63 × 1000 / 994,821.55` and `394.63 × 12 / 994,821.55` |
| preregistration commit and blob | `manifest.json` | `prereg_commit`, `prereg_blob` |
| decompressed deal-table checksums | `manifest.json` | `summary_sha256["deals.csv.gz"]`, `summary_sha256["decisions.csv.gz"]` |
| deals, rows, hand-equivalents, stage times | `manifest.json` | top-level counts and `timings` |
| session aggregates | `summaries/sessions.csv` | derived by the command in §10 |

The design resolution is computed at run time from the frozen rule, never typed. The `0.135`
value is `(2.865260 + 0.841621) × 4.64 / √16,200`.

The automated traceability test checks that each `bb` value quoted in README or the article
rounds to *some* committed summary cell. It does not bind a value to the correct policy or
column; the per-policy tables here and the spot checks above carry that binding. Extending the
test to `(policy, metric) → value` pairs would need a structured claim table, so the limitation
is recorded in `IMPROVEMENTS.md` rather than hidden.

## 12. Deviations, with their effect on the claim

1. **The preregistered resolution was not confirmed.** The preregistration, following the
   repo pilot, froze a resolution of 0.0925 bb/hand at σ = 3.1745. The campaign does not confirm
   that variance: the pooled Δ(2−0) standard error is 0.01371 at n = 97,200, implying a pooled
   standard deviation of 4.27, and the per-policy implied standard deviations run from 2.99 to
   5.34 (from the `se` column of `contrasts.csv` multiplied by √16,200). The primary resolution
   is therefore the planning 0.135 bb/hand at σ = 4.64, and 0.0925 is not used. This is the
   owner's conservative ruling (R10): 0.135 is wider than the frozen 0.0925 and does not let the
   campaign claim a finer resolution than the pilot promised. The realised per-policy MDEs,
   `(2.865260 + 0.841621) × se`, are 0.106 Adaptive, 0.087 Aggressive, 0.126 Loose,
   0.156 Mathematician, 0.137 Passive and 0.113 Tight, a range of 0.087–0.156 bb/hand. The
   0.135 figure is the design's planning value, not a guarantee for every policy: four policies
   are more precise and two less, and Mathematician's own η (+0.158) is essentially at its
   realised MDE. Effect: the claim is more conservative than the frozen number, not more
   generous, and the per-policy spread is stated wherever the resolution is used.
2. **R3 and R5 disagree.** The Monte Carlo fidelity rule and the 200-iteration slot rule fail.
   Effect: no effect is claimed as established, per preregistration §9.
3. **H4 is not a campaign-wide check.** The five-style preflop invariance is verified by
   `test_preflop_invariance_of_blind_policies` on twelve deals and by the engine's closed
   observation interface, not by a committed per-deal preflop action log over 97,200 deals.
   Effect: full-run H4 invariance rests on the invariant and the unit test, not on campaign
   evidence; the article says so.
4. **Spec §2's mixture sentence is too strong.** The spec says the five equity-blind styles'
   Δ(1−0) and Δ(2−1) at t = 0 are identically zero. The committed summaries show nonzero
   whole-hand deltas (for example Tight +0.0273 and +0.0639). The correct invariant is that
   their *preflop actions* are identical; the reveal persists after the flop. Effect: the
   pooled estimate remains descriptive, and the article uses the action-level wording.
5. **R4 was not run.** The mis-specified-belief upper bound is absent. Effect: one registered
   evidence row is missing; no gate depends on it, and `IMPROVEMENTS.md` #4 tracks it.
6. **Fork rows are fewer than the spec's 15 per deal.** A fork exists only for a street the
   control reached. The writer asserts nine full rows and up to six forks; measured rows are
   1,190,787, and hand-equivalents are 994,821.55 rather than 1,088,640. Effect: the cost model
   is conservative and no play is missing.
7. **Session focal seat.** The spec does not choose it; the implementation fixes seat 0
   (Tight). Effect: the session arm describes one policy's survival, not six.
8. **Report timing was not measured in this run.** The driver wrote `manifest.json` before
   `build_report`, so `timings["report_seconds"]` was appended only to the in-memory dict after
   serialization. The committed manifest now records `report_seconds: null` with that reason
   instead of a fabricated number. Effect: the stage is absent from the timing table; the
   non-overlapping stages still sum to 580.4 s. The driver now rewrites the manifest after the
   report stage, so later runs record it.
9. **Calibration projection label.** `projected_minutes` belongs to the recomputed 15,579-block
   plan, not the 2,700 blocks actually run. Effect: the field is not the run's projection; the
   chosen count is recorded as `n_blocks_chosen`.
10. **The pilot variance is outside the spec's reproduction band.** σ̂ = 3.1745 is −31.6 % from
    the spec's 4.64. The preregistration records the branch; item 1 records why the frozen
    0.0925 is not the reported resolution.
11. **Preregistration provenance (fixed).** The manifest previously stored the file blob under
    `prereg_commit`. It now records the commit that froze the file in `prereg_commit`
    (`528490aa7389f133e497aab54acc70314444753e`, verified by `git rev-parse 528490a^{commit}`)
    and the content hash in `prereg_blob` (`424e8484…`, verified by
    `git rev-parse HEAD:docs/preregistration.md`). The two keys are distinct, so neither
    reading is ambiguous.
12. **Manifest portability (fixed).** The full, smoke and CI manifests stored an absolute
    interpreter path in `commands`. They now store `.venv/bin/python` and repository-relative
    arguments, so no artifact contains a machine-specific home prefix. Effect: no result
    changes, and the manifest is portable.
    `test_committed_artifacts_have_no_absolute_home_paths` guards this.
13. **Timing units (fixed in code and docs).** The committed manifest's `seconds_per_hand`
    is 12-worker wall time per hand-equivalent (0.397 ms), not per-core cost; the per-core value
    is 4.76 ms. Earlier text compared the wall figure with the 17.4 ms planning cost and
    overstated the gain. The docs now report wall throughput and per-core cost separately with
    their arithmetic, and the driver writes `seconds_per_hand_wall` and
    `seconds_per_hand_core`; calibration feeds its measured per-core cost to `size_blocks`.
    Effect: no result changes; the per-core speed-up over planning is about 3.7×, not 44×.

## 13. Artifact map and regeneration

| Artifact | Content |
|---|---|
| `artifacts/manifest.json` | digest, seed, versions, commands, stage timings, counts |
| `artifacts/summaries/deals.csv.gz` | every full play and fork, 1,190,787 rows |
| `artifacts/summaries/decisions.csv.gz` | comparable and changed decision slots per deal |
| `artifacts/summaries/styles.csv` | per-policy η, components, rate, gate |
| `artifacts/summaries/contrasts.csv` | every family A/C contrast with SE, CI, Holm p, n |
| `artifacts/summaries/placebo.csv` | pooled TOST and per-policy diagnostics |
| `artifacts/summaries/mix.csv` | table A/B η and paired DiD |
| `artifacts/summaries/streets.csv` | Mathematician profile, nested row, slope |
| `artifacts/summaries/sessions.csv` | 80 session rows |
| `artifacts/summaries/robustness.csv` | R1–R7 |
| `artifacts/summaries/audit.json` | agreement, threshold, R3 inputs |
| `artifacts/figures/fig01..fig07*.png` | 300 dpi figures |
| `reports/index.html`, `reports/scenario-browser.html` | static report and browser |

`deals.csv.gz` and `decisions.csv.gz` are deterministic gzip: compression level 9, `mtime = 0`
and no stored filename, so the same rows always produce the same container. The decompressed
payload is byte-identical to the uncompressed campaign output. `manifest.json` pins it under
`summary_sha256`: `deals.csv.gz` is
`58d162b95a2f25e5e4a0a52088910ea23d426fcfbbef513a40faa354096d565b` (82,470,613 bytes) and
`decisions.csv.gz` is
`3238bea31e39f7384a76703c84d4373db2f8a44594d2d6a9ec329af6570f5fbf` (8,712,261 bytes). The
compressed files total 6.8 MB; a reader accepts either suffix, and `make verify` recomputes both
hashes.

Commands: `make full` regenerates the campaign chain; `make report` regenerates figures and HTML
from the committed summaries; `make verify` recomputes estimates, family CIs, the digest, the
decompressed summary hashes, the figures' presence and the 1-vs-4-worker hashes without
importing the analysis module. The verifier passes on the committed tree (`verify OK: artifacts
(digest, estimates, CIs, summary hashes, figures, worker hashes)`).
