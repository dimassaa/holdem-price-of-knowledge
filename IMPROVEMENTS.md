# Improvements deferred

Every deferred minor and every Phase C finding is recorded here; nothing is silently dropped.
The owner sets the priority. Phase A left no known correctness defect here; Phase C states the
remaining gaps in the claim.

| # | Area | Observation | Impact | Status |
|---|------|-------------|--------|--------|
| 1 | Engine | `GameState.history` stores tuples, not the dicts upstream used; the ported policies derive the preflop aggressor by scanning it. | none | accepted |
| 2 | Analysis | `stats.paired_bootstrap_ci` returns bootstrap SE as the sample sd of replicate means; a jackknife SE would be slightly cheaper. | cosmetic | deferred |
| 3 | Report | `reports/index.html` inlines CSS and the summary tables; a print stylesheet is not included. | cosmetic | deferred |
| 4 | Robustness | R4 (mis-specified belief: K conditions target #0 but stays in the pool) needs a leaky-pool sampler. It is registered as evidence in the preregistration but not implemented; `robustness.csv` records `not_run`. | one missing evidence row, no gate | open; reported in `docs/results.md` §9 and §12.5 |
| 5 | Docs | `docs/results.md` was a skeleton; Phase C filled it from the committed summaries. | documentation only | closed in Phase C |
| 6 | Pilot | The pilot produced 11,682 rows, not the spec's 15,120, because a fork exists only for a street the control reached. The cost model's 11.20 hand-equivalents per deal is therefore an over-estimate; the writer asserts the real invariant. | cost over-estimate, no lost rows | reported in `docs/results.md` §12.6 |
| 7 | Sizing | The repo pilot measured σ = 3.1745, outside the spec's ±25 % band around 4.64, and the preregistration froze 0.0925 bb/hand. The campaign's realized variance did not confirm the pilot: pooled sd 4.27, per-policy 2.99–5.34. | the headline's quoted resolution | resolved: primary 0.135 bb/hand, see `docs/results.md` §12.1 |
| 8 | Robustness | H4's campaign-wide gate (zero differing preflop decisions over 97,200 deals) is not recorded; only a twelve-deal unit test and the closed interface enforce it. | full-run gate evidence is weaker than the spec's wording | open; reported in `docs/results.md` §12.3 |
| 9 | Manifest | `timings["report_seconds"]` was written after the manifest was serialized, so the report stage had no field of its own. | one timing is a residual of the 586 s harness total | resolved: the driver rewrites the manifest after reporting; this run records `null` with the reason (`docs/results.md` §12.8) |
| 10 | Calibration | `projected_minutes` describes the recomputed 15,579-block plan, not the 2,700 blocks actually chosen. | the label can mislead; `docs/results.md` §3 explains it | deferred |
| 11 | Spec wording | Spec §2 says the five equity-blind styles have identically zero whole-hand Δ(1−0) and Δ(2−1) at t = 0. The correct invariant is that their *preflop actions* are identical; whole-hand deltas are nonzero because the reveal persists. | wording only; the pooled estimate stays descriptive | reported in `docs/results.md` §12.4 and ARTICLE §7 |
| 12 | Statistics | The per-policy placebo diagnostics are at the margin (Adaptive +0.066 bb/hand, CI [+0.002, +0.132]), and Mathematician's own placebo rate is 3.70 %. A per-policy η may therefore contain Monte Carlo noise even when the pooled TOST passes. | interpretation caveat; no gate change | reported in `docs/results.md` §8 and ARTICLE §5 |
| 13 | Provenance | `manifest.json` recorded `prereg_commit` as the Git *blob* of `docs/preregistration.md` (`424e8484…`), not the commit that froze it (`528490a`). | the field was mislabelled; content was still hash-pinned | resolved: distinct `prereg_commit` and `prereg_blob` keys, guarded by `test_manifest_prereg_records_commit_and_blob` |
| 14 | Portability | The full, smoke and CI manifests stored an absolute home path in `commands`; summaries and figures stay portable. | the manifest was not byte-identical across machines | resolved: repository-relative commands, guarded by `test_committed_artifacts_have_no_absolute_home_paths` |
