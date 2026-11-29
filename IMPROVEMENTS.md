# Improvements deferred from Phase A

Every deferred minor is recorded here; nothing is silently dropped. The owner sets the
priority. Phase A itself must not leave known correctness defects here.

| # | Area | Observation | Impact | Status |
|---|------|-------------|--------|--------|
| 1 | Engine | `GameState.history` stores tuples, not the dicts upstream used; the ported policies derive the preflop aggressor by scanning it. | none | accepted |
| 2 | Analysis | `stats.paired_bootstrap_ci` returns bootstrap SE as the sample sd of replicate means; a jackknife SE would be slightly cheaper. | cosmetic | deferred |
| 3 | Report | `reports/index.html` inlines CSS and the summary tables; a print stylesheet is not included. | cosmetic | deferred |
