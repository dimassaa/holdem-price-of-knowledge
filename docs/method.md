# Method

Every modeling choice the campaign depends on, with its cost if wrong. The
authority is `specs/holdem-price-of-knowledge/SPEC.md`; this file records how
the implementation realises it and where it must be read as a limitation.

## 1. Question and estimand

The unit is the **deal**. One focal seat receives perfect knowledge of *k* of
the two hole cards of one designated opponent, from the start of street *t*
onward; the deck, button, focal seat, opponent and every pre-reveal action are
held fixed. The estimand is the per-deal paired difference in the focal seat's
net, in bb, averaged over deals:

* Δ(1−0) = mean of `net(k1a) − net(k0)` and `net(k1b) − net(k0)`, so the
  revealed card is averaged over, never sampled;
* Δ(2−1) = `net(k2) − (net(k1a) + net(k1b))/2`;
* η = Δ(2−0) = `net(k2) − net(k0)`, which equals Δ(1−0) + Δ(2−1) exactly;
* DiD = η on table B minus η on table A, paired within deal.

All are bb per hand for the focal seat. Percentile bootstrap intervals over
deals (10,000 resamples); family A uses Holm over 12 sign-flip tests, family C
over 6. A null is a valid result and is reported as such.

## 2. Rules

6-max pot-limit Hold'em, integer chips, sb 1, bb 2, stack 200 chips = 100 bb,
reset every hand; no rake, ante, straddle, rebuy. The button posts the small
blind. Preflop the first actor is two seats left of the button (the button
heads-up); postflop it is one seat left. Actions: fold, check, call, bet,
raise, all-in. The pot-limit cap is `pot_prior + all street bets + 2 ×
to_call` as a **total wager**. At most four aggressive actions per street. Side
pots are layered by contribution with folded money in the level widths and
dead layers rolled down. Ties split as floats.

Two additions to upstream are required by the experiment, not rule changes:
`snapshot()`/`restore()` at street boundaries for the k = 2 forks, and a
`decide` callback so scripted rule tests and the production path share one
betting implementation.

## 3. Information boundary

A policy receives only an immutable `Observation` and a sealed
`EquityOracle`. `Observation.__slots__` is the spec's fifteen-field whitelist;
no field can hold another seat's cards. `EquityOracle.__slots__ = ()`, and
`known`/`target` live only in `make_oracle`'s closure. The single treatment
channel is the scalar `oracle.equity(hole, board, n_opp)`.

Three gates make the claim testable:

1. `test_observation_is_closed` — exact field whitelist and types.
2. `test_policies_source_scan` — AST scan: only Observation fields may be
   attribute-accessed on `obs`; imports limited to `numpy` and
   `pokervoi.{actions,cards,ranges}`.
3. `test_tripwire_no_hidden_access` — during every `Policy.act`, each
   non-acting seat's hole is replaced by a `Bomb` that raises on access,
   indexing, iteration or conversion; 200 deals must produce byte-identical
   nets. A signature that could reach hidden cards fails here.

`test_oracle_has_no_attribute_channel` additionally proves `vars(oracle)`
raises and `repr` leaks neither the seed nor the known cards.

## 4. Belief and treatment

`pool = 52 − H − B − K`, with *K* removed always, live or folded: those cards
are in a hand and cannot be on the board or in another opponent's. For a live
target, opponent #0 is `K` plus `2 − |K|` drawn cards; other opponents draw two
each; the runout takes the last `5 − |B|`. A folded target leaves every
opponent unconstrained, still with *K* out of the pool. The placebo is a sham
reveal of `H[1]` to the focal seat: *K* is already in *H*, so the pool is
exactly the k = 0 pool and no opponent is conditioned.

**The control does not remove *K*** (spec 12.2). Doing so would hand the
control the treatment and make the estimand a difference between two informed
seats.

Precision parity: both arms use 400 Monte Carlo iterations. The informed pool
is smaller by |*K*|, so precision changes while centering does not; the
placebo TOST measures the resulting decision noise.

## 5. Seeding and pairing

`subseed(master_seed, *labels) = SeedSequence(entropy=master_seed,
spawn_key=labels)`, all labels integers, first label a namespace (1 deck,
2 design, 3 equity, 4 bootstrap/permutation, 5 session). The deck is
`Generator(subseed(ms,1,deal)).shuffle(arange(52))`. The button is
schedule-only. Every equity call is keyed
`(master_seed, 3, deal, street, seat, state_hash, salt)`, where `state_hash` is
the first 8 bytes of a BLAKE2b over the canonical bytes of `(sorted board,
pot, to_call, live bitmap, sorted own hole, n_opp)`. Identical states get
identical uniform keys in every arm — the strongest available
common-random-numbers pairing. `salt = 0` for primary arms, 1 for the placebo.
`decision_ordinal` appears nowhere: it advances only when a decision is taken,
so it would decorrelate the arms' noise exactly where the effect is measured.

## 6. Design

`j = d mod 36`, `block = d // 36`, `focal = j mod 6`,
`button = (j//6 + focal) mod 6`. Every (focal seat, button) pair occurs once
per 36 deals; the focal position `(−j//6) mod 6` is a function of the block
only, so position is orthogonal to style. The designated opponent is
`g = (f + 1 + (r mod 5)) mod 6` with `r` the first word of
`subseed(ms,2,d).generate_state(1)`. Table A seats the six styles by seat;
table B keeps the focal style and fills clockwise from *f+1* with
(Loose, Aggressive, Loose, Aggressive, Loose). Both tables play the same deal.

Arms: table A `k0, k1a, k1b, k2, placebo`; table B `k0, k1a, k1b, k2`; plus
k = 2 forks at streets 1, 2 and 3 from the k = 0 snapshot. A fork is a real
committed row only when the control reached that street; the writer asserts
nine full rows per deal and up to six forks, not the spec's assumed fifteen.
The difference is a cost over-estimate, never a missing record (see
`IMPROVEMENTS.md`).

## 7. Metrics and statistics

Per-deal focal net is `(stack_after − stack_before)/bb`. Decision-change rate
is a **per-decision** proportion on identical states
`(deal, street, acting seat, sorted board, pot, to_call, live bitmap, sorted
own hole)`, pooled over deals, with a deal-clustered bootstrap interval.
Wilson intervals are used for proportions; McNemar exact for paired binary
contrasts; every reported p-value is Holm-adjusted within its family. The
placebo gate is TOST at α = 0.025 per one-sided test with margin 0.06 bb/hand
on the pooled Δ(P−0); the 95 % interval must lie inside ±0.06. Its false-void
rate at the planning σ is 3.8 %.

The resolution sentence is computed, never typed:
`(2.865260 + 0.841621) × σ / √16,200`. The preregistration froze 0.0925 bb/hand
at the pilot σ = 3.1745; the campaign's pooled σ = 4.27 (per-policy 2.99–5.34)
did not confirm it, so the primary figure is the conservative planning 0.135 at
σ = 4.64 (owner ruling R10), and the realised per-policy MDEs run 0.087–0.156.
At the fallback n = 4,050 it is 0.270. The optimistic σ = 3.8 value (0.111) is
quoted only as that bound.

The confirmatory sign-flip tests are one-sided (`mean > 0`), while 2.865260 is
Holm's two-sided threshold; the one-sided threshold is ≈2.638. The quoted MDEs
are therefore conservative: at σ = 4.64 the one-sided 80 %-power value is about
0.127, not 0.135. The frozen, wider figure is the one reported.

## 8. Simplifications and cost if wrong

| Simplification | Why | Cost if wrong |
|---|---|---|
| Fixed 100 bb stacks, reset per hand | removes upstream's first-passage survival confound | no stack-depth or bankroll effects; truncates the value of information in deep spots |
| No action-based belief updating | brief ruling 5 | Δ is a lower bound on what a real player extracts |
| Monte Carlo at 400 iterations | speed | decisions near a threshold flip on noise; measured by the placebo and audited at 1,600 and 200 |
| `Adaptive` window empty per deal | a deal must be an independent unit | its adaptivity is unexercised; H5's expectation for it is weak |
| Pot-limit, not no-limit | upstream rules | bet-sizing leverage is capped; the value of information is plausibly smaller |
| Ties pay float shares | upstream `pay_out` | non-integer stacks; tests use `pytest.approx` |
| Preflop table from 40,000 iterations/class | upstream design | ranges could differ by one class; the table is frozen and committed with a sha256 sidecar |
| Blind seating by seat, not by position | the schedule makes position orthogonal to style over a block | none within a block; a partial block is unbalanced |

## 9. Runtime and reproducibility

The smoke path is 180 deals, table A, five arms, 1 worker; it is a bound, not
an inference. The full path is 2,700 blocks (97,200 deals) on 12 workers,
with the session arm, MC audit, ablation and all summaries. `make full` first
calibrates **per-core** ms per hand-equivalent on both tables, re-prices the
block count by the frozen rule, writes the projection to the manifest, and
refuses to start above 40 projected minutes. The campaign then reports its
**wall throughput** and its **per-core cost** as separate fields, because only
the latter is comparable with the one-worker calibration or the planning
figure. It never truncates n silently.

Seeds flow from one master seed; rows are sorted by `(deal, table, arm)`;
floats are written with `f"{x:.10g}"`; figures are saved with
`metadata={"Software": None, "Creation Time": None}`. The two per-deal tables,
`deals.csv.gz` and `decisions.csv.gz`, are written as deterministic gzip
(level 9, `mtime = 0`, no stored filename) so a campaign checkout stays small;
their decompressed payload is byte-identical to the plain CSV. The manifest
records each payload's SHA-256 and byte count under `summary_sha256`, readers
accept either the `.csv` or `.csv.gz` suffix, and `make verify` recomputes the
hashes. A test runs three deals at 1 and 4 workers and compares the serialised
bytes, and `make verify` recomputes the estimates and family CIs with
independent code.

## 10. Threats to validity

* Fixed policies: the answer is what this class can *use*, not the value of
  information in poker. A null means the class cannot act on the cards.
* 95.5 % of pilot deals have identical payoffs across arms: the consequence
  is a per-decision metric and a placebo gate, not a claim of a small effect.
* The multiway decision rule is a pot-odds threshold almost always on the fold
  side; that structure, not the information, can be the binding constraint.
* One revealed opponent, two deterministic semi-bluff branches, pot-limit
  only, 100 bb resets, and Monte Carlo decisions at 400 iterations.
* A placeholder-to-result substitution in README/ARTICLE is checked by a test
  that every number in the docs traces to a committed summary.
