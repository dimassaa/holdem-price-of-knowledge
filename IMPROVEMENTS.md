# Improvements deferred from Phase A

Every deferred minor is recorded here; nothing is silently dropped. The owner sets the
priority. Phase A itself must not leave known correctness defects here.

| # | Area | Observation | Impact | Status |
|---|------|-------------|--------|--------|
| 1 | Engine | `GameState.history` stores tuples, not the dicts upstream used; the ported policies derive the preflop aggressor by scanning it. | none | accepted |
| 2 | Analysis | `stats.paired_bootstrap_ci` returns bootstrap SE as the sample sd of replicate means; a jackknife SE would be slightly cheaper. | cosmetic | deferred |
| 3 | Report | `reports/index.html` inlines CSS and the summary tables; a print stylesheet is not included. | cosmetic | deferred |
| 4 | Robustness | R4 (mis-specified belief: K conditions target #0 but stays in the pool) needs a leaky-pool sampler. It is registered as evidence in the preregistration but not implemented; `robustness.csv` marks it `not_run`. | a missing evidence row, no gate | deferred to Phase C |
| 5 | Docs | `docs/results.md` is a skeleton; Phase C fills it from the committed summaries. | documentation only | deferred to Phase C |
| 6 | Pilot | The pilot produced 11,682 rows, not the spec's 15,120, because a fork exists only for a street the control reached. The cost model's 11.20 hand-equivalents per deal is therefore an over-estimate; the writer asserts the real invariant. | cost over-estimate, lost rows | reported to the controller |
| 7 | Sizing | The repo pilot measured sigma 3.1745, outside the spec's ±25 % band around 4.64. The preregistration freezes the re-measured sigma and reports the 0.0925 resolution alongside the planning 0.135. | the headline's quoted resolution | reported to the controller |
