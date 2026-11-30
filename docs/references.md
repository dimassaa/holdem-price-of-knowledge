# References

Every entry was verified on 2026-11-29 against Crossref, the arXiv API or the
NeurIPS proceedings, as recorded in the spec. No citation is from memory.
`test_references_have_doi_and_date` enforces the shape of each row.

| # | Reference | Identifier | Verified | Used for |
|---|---|---|---|---|
| 1 | Brown & Sandholm 2018, "Superhuman AI for heads-up no-limit poker: Libratus beats top professionals", *Science* 359(6374):418–424 | DOI 10.1126/science.aao1733 | 2026-11-29 | equilibrium solvers do not price information under fixed policies |
| 2 | Brown & Sandholm 2019, "Superhuman AI for multiplayer poker", *Science* 365(6456):885–890 | DOI 10.1126/science.aay2400 | 2026-11-29 | six-player equilibrium is not the target here |
| 3 | Howard 1966, "Information Value Theory", *IEEE Trans. Syst. Sci. Cybern.* 2(1):22–26 | DOI 10.1109/TSSC.1966.300074 | 2026-11-29 | definition of the value of information |
| 4 | Kuhn 1950, "A Simplified Two-Person Poker", *Contributions to the Theory of Games I*, Ann. of Math. Studies 24, 97–104 (Crossref prints the container year 1951) | DOI 10.1515/9781400881727-010 | 2026-11-29 | clairvoyance benchmark in a two-player game |
| 5 | Southey et al. 2005, "Bayes' Bluff: Opponent Modelling in Poker", UAI'05, 550–558 | arXiv:1207.1411 · https://arxiv.org/abs/1207.1411 | 2026-11-29 | belief-conditioned play in a small game |
| 6 | Zinkevich et al. 2007, "Regret Minimization in Games with Incomplete Information", NeurIPS 20 | https://proceedings.neurips.cc/paper/2007/hash/08d98638c6fcd194a4b1e6992063e944-Abstract.html | 2026-11-29 | CFR's convergence guarantee is two-player zero-sum only |
| 7 | Billings et al. 2002, "The challenge of poker", *Artificial Intelligence* 134(1–2):201–240 | DOI 10.1016/S0004-3702(01)00130-8 | 2026-11-29 | fixed-policy simulation as a research instrument |
| 8 | Bowling et al. 2017, "Heads-Up Limit Hold'em Poker Is Solved", *CACM* 60(11):81–88 | DOI 10.1145/3131284 | 2026-11-29 | solved games are two-player limit games |
| 9 | dimassaa/texas-holdem-battle @ 67c94d9563169426a4d86cdfc9e1ce5fca4297de (2026-09-12), README §Limitations and `poker/` sources | https://github.com/dimassaa/texas-holdem-battle/tree/67c94d9563169426a4d86cdfc9e1ce5fca4297de | 2026-11-29 | the engine ported here; it ships no LICENSE file, hence NOTICE |

Claims are narrowed to what each source supports. Zinkevich et al. is cited
for CFR's convergence guarantee in two-player zero-sum games, which is why
equilibrium is not the target in a six-player general-sum game against fixed
opponents — not as a claim that CFR addresses the value of information.
Kuhn benchmarks clairvoyance and Southey et al. study belief-conditioned play,
both in games far smaller than this one; neither prices a reveal in a six-way
pot-limit game with four betting rounds, and we located no such benchmark. The
article uses all nine rows; no reference was added after the 2026-11-29
verification.

The upstream repository is the same owner's work (R1.1). It is not described
as third-party MIT code anywhere; see `NOTICE`.
