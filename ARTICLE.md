# The price of knowledge in six fixed Hold'em policies

## Abstract

What is one opponent's hole-card information worth to a seat that cannot bluff? We gave one
focal seat in 6-max pot-limit Hold'em perfect knowledge of zero, one or two hole cards of one
designated opponent from the preflop on, and played every treatment on the same 97,200 deals.
Each of six ported policies was the focal seat on 16,200 deals. The design resolves 0.135
bb/hand per policy at 80 % power (Holm, m = 12). Two-card estimates span +0.091 to +0.211
bb/hand; that span is a descriptive range of six policy-specific point estimates, not a
confidence interval. All six unadjusted 95 % CIs exclude zero, but only Loose (+0.211, 95 % CI
[+0.144, +0.278], n = 16,200) cleared the preregistered H1a ∧ H1b conjunction. The pooled
+0.143 (95 % CI [+0.117, +0.170], n = 97,200) is descriptive. The placebo passed TOST
equivalence (+0.026 bb/hand, 95 % CI [−0.003, +0.055], margin ±0.06), but the Monte Carlo
fidelity check R3 disagrees, so we report the measured value within this policy class and
claim no established effect. Nothing here is poker profitability.

## 1. Introduction

Give one seat in six-handed pot-limit Hold'em perfect knowledge of *k* of one opponent's two
hole cards from a chosen street onward, and change nothing else. What does that knowledge buy,
in big blinds per hand, when the seat and its opponents follow fixed policies? It asks how a
class of decision rules converts an information advantage into chips, and whether the price
depends on the policy and the opponent mix.

Solvers do not answer it. Equilibrium methods compute strategies for two-player zero-sum games
and approximations with no guarantee for a six-player general-sum table (Brown & Sandholm 2018,
2019; Zinkevich et al. 2007; Bowling et al. 2017). Even a solved game would not price a fixed
shock to a seat that does not re-optimise: the object is a property of the policies.
Value-of-information theory supplies the definition — the change in expected value when an
information set is refined (Howard 1966) — but not the number. Clairvoyance benchmarks exist
only for Kuhn poker and small two-player limit games (Kuhn 1950; Southey et al. 2005); none
prices a reveal in a six-way pot-limit pot. The upstream engine documents a survival confound: tables
self-destruct under first-passage ruin, so raw win rates mix profit with survival. Fixed 100 bb
stacks reset every hand remove it at the cost of stack-depth effects.

This paper contributes a deal-paired per-policy estimate with 95 % intervals and a stated
resolution; a numpy-only, byte-reproducible six-max engine with a sealed information boundary;
two negative controls (five policies never read equity preflop, so their preflop actions must be
identical across arms; a sham reveal of an already-held card must be null); and a finding about
what this policy class can use and pay for. The non-claim matters as much: the policies are
fixed and non-adaptive, with no randomized bluffing and no bet-size deception (two deterministic
semi-bluff branches are inherited and retained), pot-limit rules, 100 bb resets and one revealed
opponent. This is the value of card knowledge within this no-bluff policy class, not poker
profitability, not an equilibrium price, and not a statement about a player who adjusts.

## 2. Related work

Brown and Sandholm (2018, 2019) describe superhuman heads-up and six-player poker agents that
optimise strategies rather than price a fixed reveal. Zinkevich et al. (2007) introduced
counterfactual regret minimisation with a convergence guarantee for two-player zero-sum games —
exactly why equilibrium is not the target in a six-player general-sum game against fixed
opponents. Bowling et al. (2017) report a solved heads-up limit game, again two-player. Howard
(1966) defines the value of information; Kuhn (1950) and Southey et al. (2005) price clairvoyance
and belief-conditioned play in far smaller two-player games. Billings et al. (2002) motivate
fixed-policy simulation as a research instrument. The upstream `dimassaa/texas-holdem-battle`
repository supplies the six policies and the betting engine and documents the survival confound.
All nine were verified on 2026-11-29; identifiers are in `docs/references.md`.

## 3. Rules and model

The variant is 6-max pot-limit Hold'em with integer chips: blinds 1/2, stack 200 chips (100 bb)
reset every hand, no rake, ante, straddle or rebuy. The button posts the small blind; preflop
the first actor is two seats left of the button, postflop one seat left. Actions are fold, check,
call, bet, raise and all-in. The pot-limit cap is the prior pot plus all street bets plus twice
the amount to call, applied as a total wager. At most four aggressive actions are allowed per
street. Side pots are layered by contribution; ties split as floats.

The six policies are ported with their decision rules unchanged: a 169-class preflop range
table, per-street heads-up equity floors, style factors, and a multiway continuation rule of pot
odds times the style factor. Mathematician alone adds a pot-odds surplus and a preflop entry
floor, so it is the only style that reads equity before the flop. Adaptive re-reads its range
when tightening, but its window is empty within a deal, so its adaptivity is unexercised.

The information boundary is the core of the design. A policy sees an immutable `Observation`
with its own hole cards, the public board, pot, amounts, stacks, live seats, history and legal
actions, plus a sealed `EquityOracle`. The oracle closes over the revealed set and the target
and exposes only `equity(hole, board, n_opp)` and `pot_odds()`. There is no engine state, no
opponent hole cards, no reveal set and no random-number generator on the policy path.
Field-whitelist, AST, tripwire and oracle-channel tests gate the build.

The treatment removes the revealed set *K* from the pool in every arm, live or folded, because
those cards are in a hand and cannot be on the board or in another opponent's hand. A live
target's designated opponent is *K* plus the remaining unknown cards; other opponents and the
runout draw from what is left. A folded target leaves every opponent unconstrained, with *K*
still excluded. The control does not remove *K*: doing so would hand the control the treatment.
The placebo reveals a card the focal seat already holds, so its posterior equals the k = 0
posterior and its expected effect is zero. Both arms use 400 Monte Carlo iterations; the
informed pool is smaller by |*K*|, so precision changes while centering does not.

Two simplifications are consequential. Fixed 100 bb stacks reset every hand remove the upstream
survival confound but truncate the value of information in deep spots. No action-based belief
updating makes the measured effect a lower bound on what a real player could extract, while
ensuring that the only treatment is the card reveal. The rest — 400 iterations, pot-limit,
one revealed opponent, an empty Adaptive window — are costed in `docs/method.md`.

## 4. Method

The unit is the deal. A schedule assigns focal seat and button so that every (seat, button) pair
occurs once per 36 deals and position is orthogonal to style; the designated opponent is a
seeded draw from the other five seats. Each deal is played in five arms on table A (k0, k1a,
k1b, k2, placebo) and four on table B, plus k = 2 forks from the k0 snapshot at streets 1–3. For
k = 1 the estimand averages the two single-card arms exactly; the revealed card is averaged
over, never sampled. Arms share the deck, button, focal seat, opponent and every pre-reveal
action, and equity seeds are keyed to the decision state, so identical states draw identical
uniforms across arms. A fork exists only when k0 reached that street.

The sample size is set by the budget, not the target effect. The frozen rule fixes 2,700 blocks,
97,200 deals and 16,200 deals per policy at a planning contrast standard deviation of 4.64. The
resolution is 0.135 bb/hand per policy: `(2.865260 + 0.841621) × 4.64 / √16,200`, where 2.865260
is Holm's smallest two-sided threshold for twelve tests. This is an 80 %-power minimum detectable
effect, not a threshold on an observed interval. The preregistration fixed exactly 2,700 blocks
before the campaign: no interim look, no extension, no early stop.

Family A contains twelve tests: for each policy, one revealed card beats none (H1a) and the
second card beats the first (H1b), with Holm correction regardless of which policies clear the
decision-change gate. The per-policy headline η = Δ(2−0) equals Δ(1−0) + Δ(2−1) exactly, so it
gets a 95 % interval but no separate test; it is supported only if both H1a and H1b are. Family
C tests whether the effect is larger against a loose–aggressive table, paired within deal, with
Holm over six tests. Only these families decide. Intervals are
unadjusted 95 % percentile bootstrap intervals over deals with 10,000 resamples and deal indices
moved together across arms; Holm decisions use exact sign-flip permutation tests.

The decision-change rate is a per-decision proportion on identical states (same deal, street,
seat, board, pot, amount to call, live bitmap and hole cards); states are matched by content, so
it stays defined after the arms diverge. A policy below 1 % is a negative control; all six clear
it. The placebo gate is a pooled TOST equivalence test at α = 0.025 per side, margin 0.06
bb/hand: the 95 % interval must lie inside ±0.06. H4 requires five policies to take identical
preflop actions; it is checked by a twelve-deal unit test, not a campaign-wide log, a limitation
discussed below.

The audit re-runs 972 deals (1 %) at 1,600 and 200 iterations. The battery adds a seed split
(R1), a hurdle summary (R2), the 1,600-versus-400 fidelity rule (R3), a mis-specified-belief
sensitivity (R4, not run), a 200-iteration slot check (R5), a semi-bluff ablation (R6), and a
split by target-live status (R7). R1–R3 are gates on the record; disagreement limits what the
article may claim.

## 5. Results

Table 1 gives the per-policy estimates at the preflop on table A. Every point estimate is
positive and every unadjusted 95 % CI excludes zero, but the confirmatory picture is narrower.
H1a clears Holm for Adaptive, Loose and Mathematician; H1b clears it for Aggressive, Loose,
Passive and Tight. Only Loose clears both; the other five are measured.

| Policy | η (bb/hand) | 95 % CI | Δ(1−0) | Δ(2−1) | H1a; H1b | H1c |
|---|---|---|---|---|---|---|
| Adaptive | +0.097 | [+0.042, +0.154] | +0.047 | +0.050 | pass; fail | not supported |
| Aggressive | +0.125 | [+0.079, +0.171] | +0.019 | +0.106 | fail; pass | not supported |
| Loose | +0.211 | [+0.144, +0.278] | +0.081 | +0.131 | pass; pass | **supported** |
| Mathematician | +0.158 | [+0.073, +0.240] | +0.089 | +0.069 | pass; fail | not supported |
| Passive | +0.176 | [+0.105, +0.249] | +0.025 | +0.151 | fail; pass | not supported |
| Tight | +0.091 | [+0.034, +0.153] | +0.027 | +0.064 | fail; pass | not supported |

The pattern is about policies, not poker. The confirmatory support comes from the second card for
Aggressive, Passive and Tight, whose first-card intervals cross zero, and from the first card
for Adaptive and Mathematician, whose second-card tests do not clear Holm; only Loose clears both. Tight's 0.091 bb/hand is below the
0.135 bb/hand resolution and its H1a test fails, so it is not a small established effect. The
ordering does not follow equity use: Loose is largest, Mathematician third, Adaptive fifth. H5
is not supported.

The pooled estimate is +0.143 bb/hand (95 % CI [+0.117, +0.170], n = 97,200), descriptive and
not the value of preflop knowledge. Five policies never consult equity before the flop, so the
preflop decision component of the pooled number is Mathematician's alone; the others' whole-hand
deltas are nonzero because the reveal persists after the flop. The per-policy estimates are the
estimand.

Family C finds no mix effect. Table-B point estimates are higher for five of six policies, but
every paired DiD 95 % CI crosses zero and every Holm p is at least 0.334; the largest is Loose
at +0.103 bb/hand (95 % CI [−0.026, +0.228]). No mix effect is supported.

The exploratory street profile is Mathematician-only, on the common population reaching the
river in k = 0 (n = 6,906). Estimates fall monotonically: +0.371 bb/hand at the preflop, +0.235
at the flop, +0.151 at the turn and +0.062 at the river, slope −0.101 bb/hand per street (95 % CI
[−0.156, −0.045]). The negative slope is the information-dominance direction. For the other five
policies the preflop and flop rungs are identical by construction, so this is not a cross-policy
ladder. The nested preflop row (+0.158 bb/hand, n = 16,200) is not comparable.

![Figure 1](artifacts/figures/fig01_per_style_value.png)

*Figure 1. η = Δ(2−0) per policy at the preflop, table A, in bb/hand; n = 16,200 deals per
policy; bars are unadjusted 95 % bootstrap intervals. The gate is not a
confirmatory test.*

![Figure 3](artifacts/figures/fig03_decision_change.png)

*Figure 3. Per-decision change rate on identical states, percent, with 95 % deal-clustered
bootstrap intervals, n = 16,200 per policy. The line is the 1 % gate; the pooled placebo rate is
1.37 %, so a rate just above the line is mostly Monte Carlo churn.*

The placebo is the noise floor: +0.026 bb/hand (95 % CI [−0.003, +0.055]) pooled over 97,200
deals, inside the ±0.06 margin (TOST, α = 0.025 per side). Adaptive's +0.066 bb/hand (95 % CI [+0.002, +0.132]) is at the margin and its 1.13 % rate is
below the 1.37 % pooled placebo rate; Mathematician's own placebo rate is 3.70 % against 5.70 %,
so much of its sensitivity is noise at the decision threshold.

![Figure 4](artifacts/figures/fig04_placebo_and_zero_mass.png)

*Figure 4. Left: pooled Δ(placebo−0) with its 95 % CI against the ±0.06 TOST margin, n = 97,200.
Right: share of deals with negative, zero and positive Δ(2−0) by policy, split by whether the
target was live at the first post-reveal decision.*

The audit tells a mixed story. Decision-slot agreement at 1,600 iterations is 0.990, above the
pilot-derived threshold of 0.982, so the agreement check passes. But R3 fails: on the 972-deal
audit subsample the 1,600-iteration estimate is 0.356 bb/hand against 0.113 at 400, and the
difference exceeds the 0.5-SE bound. The 200-iteration slot agreement is 0.988, below its 0.99
rule. Both MC checks say the 400-iteration budget is marginal for the effect size and the
magnitude is not robust to the budget.

![Figure 2](artifacts/figures/fig02_street_profile.png)

*Figure 2. Mathematician's Δ(2−0) by reveal street on the common river-reaching population,
n = 6,906 deals; bars are 95 % bootstrap intervals. The profile is exploratory and one policy;
the five equity-blind policies are flat between the preflop and flop arms by construction.*

![Figure 5](artifacts/figures/fig05_table_mix.png)

*Figure 5. Paired dumbbell of η on table A and table B, n = 16,200 paired deals per policy; all
DiD intervals cross zero. A loose–aggressive table does not establish a higher price.*

The session arm is descriptive: forty paired sessions of up to 500 hands, k = 2 ahead on average
and ruining less often, but the standard error is large relative to the effect and the focal seat is
fixed. It answers the survival question, not the per-hand price. Aggregates are in
`docs/results.md`; `artifacts/figures/fig06_session.png` shows the ECDF, and
`artifacts/figures/fig07_equity_shift.png` is the mechanism figure and the browser's static
fallback.

## 6. Robustness

R1 agrees: every even- and odd-block half-sample estimate lies inside the full-sample 95 % CI
(12 of 12). R2 agrees: each mean has the sign of P(non-zero) × E[Δ | non-zero] (6 of 6), with
91.9–98.5 % of deals exactly zero and non-zero probabilities from 1.55 % to 8.12 %. R3
disagrees, and R5 disagrees. R4 was registered as evidence but not implemented; `robustness.csv`
records `not_run`. R6 is descriptive: a 180-deal semi-bluff ablation leaves the pooled delta at
−0.122 bb/hand with and without. R7 is descriptive and coherent: with a live target at the first
post-reveal decision, per-policy deltas run from +0.151 to +0.378 bb/hand; with a folded target
they run from −0.030 to +0.025. The value comes from reading a live opponent.

The preregistration says that if R1–R3 disagree, the article reports the disagreement and claims
nothing beyond it. R3 disagrees. We therefore do not convert Loose's family-A result into an
established price, even though it is the one policy that clears the conjunction at the 400-
iteration budget. The article reports the measured estimates, the gate evidence and the failure.

## 7. Threats to validity

The strongest objection is the Monte Carlo fidelity failure: effects are estimated from 400
iterations per query, at 1,600 the pooled estimate on a 1 % subsample moves beyond the
preregistered bound, and the 200-iteration agreement misses its rule. Decisions are stable
enough for the audit's agreement test; the magnitude is not. Every estimate is conditional on
the 400-iteration budget. The preregistered fallback was not run and would not rescue the
resolution.

The policy class may be unable to act on the information. Rates are 1.13–5.70 % against a 1.37 %
pooled placebo rate; Mathematician's own placebo rate is 3.70 %. Much of the apparent change is
noise. A positive estimate is what these policies did; a null would have meant the class could
not use the cards, not that the cards are worthless. The 1 % gate was not changed, but it is
weak: Adaptive clears it at 1.13 % while sitting below the pooled placebo rate.

The scope is fixed. Policies do not adapt to being read; there is no randomized bluffing and no
bet-size deception, though two deterministic semi-bluff branches remain; one opponent is
revealed; stacks reset at 100 bb; the game is pot-limit; there is no rake or action-based belief
updating. The measured value is a lower bound on what a real player could extract in one sense
and an artifact of this policy class in another; neither licenses a claim about poker
profitability. The session arm fixes the focal seat at seat 0 (Tight), so it describes one
policy's survival.

Two methodological limits remain. H4 is verified by a twelve-deal unit test, not a campaign-wide
preflop action log, so full-run invariance rests on the engine invariant and that test. And the
spec's statement that the five equity-blind policies have identically zero Δ(1−0) and Δ(2−1) at
the preflop is true of their preflop actions, not their whole-hand deltas; the committed
estimates are nonzero because the reveal persists after the flop. We use the action-level
invariant.

## 8. Reproducibility

`make full` regenerates every summary and figure from the committed inputs; `make verify`
recomputes the per-policy estimates and family CIs with independent code, checks the config
digest, and compares three deals at one and four workers. The campaign used Python 3.12.14,
numpy 2.5.5, master seed 20261129, config digest `e63a49d0c7caef03`, 12 workers and preregistration
commit `528490a` with file blob `424e848`; the manifest records both keys. The manifest records
97,200 deals, 1,190,787 rows, 994,821.55 hand-equivalents
and 0.397 ms per played hand. Non-overlapping stage times sum to 580.4 s; the report stage was
not measured in this run because the manifest was serialized before it, and the manifest now
records the omission. The
smoke path takes 5.7 s of manifest stages, the test suite 15.1 s and `make verify` 23.8 s. Summaries and figures are byte-stable across reruns and worker counts; the twelve-deal
digest is pinned, and every headline number here is a rounded committed value; `docs/results.md`
names the source column.

## 9. Conclusion

Within six fixed, non-deceptive policies at 100 bb in 6-max pot-limit Hold'em, revealing both of
one designated opponent's hole cards is estimated at +0.091 to +0.211 bb/hand at the preflop,
n = 16,200 per policy; that is a descriptive range across six separate policy estimates, not a
confirmed interval. Only Loose clears the preregistered H1a ∧ H1b conjunction, at +0.211
bb/hand (95 % CI [+0.144, +0.278]). The placebo passes TOST equivalence, all six policies pass
the decision-change gate, and the opponent-mix family has no supported contrast. The exploratory
Mathematician street slope is −0.101 bb/hand per street (95 % CI [−0.156, −0.045]), in the
information-dominance direction.

R3 disagrees, so the value is reported, not established. What this study establishes is the
measurement: a sealed-information engine, deal-paired per-policy estimates with intervals and a
stated resolution, a passing placebo gate, and evidence that the policy class is the binding
constraint. It does not establish a price for information in poker, a profitable strategy, or an
effect outside this policy class and rule set. The honest headline is
conditional, and the condition is the class.
