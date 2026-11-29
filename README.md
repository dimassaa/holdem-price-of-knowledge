# holdem-price-of-knowledge

What is the win-rate value, in bb/hand, of revealing 0, 1 or 2 hole cards of one opponent
to one focal seat in 6-max pot-limit Hold'em played by six fixed non-deceptive policies,
and does it depend on the opponent mix?

> **Phase A skeleton.** Every number below is a placeholder substituted at build time from
> `artifacts/summaries/` by Phase C. Nothing here is a result yet.

## Headline

{{HEADLINE}}

Per policy: {{PER_STYLE_TABLE}}

Resolution of the design: {{RESOLUTION}} bb/hand (family A, Holm m = 12).

## What this is

A deal-paired experiment. Each deal is played in five arms on table A (`k0`, `k1a`, `k1b`,
`k2`, placebo) and four on table B (`k0`, `k1a`, `k1b`, `k2`), plus three `k = 2` forks from
the `k0` snapshot at streets 1–3. The focal seat receives perfect knowledge of *k* hole cards
of one designated opponent from the start of street *t*; nothing else changes. The policies
are fixed and non-deceptive, so the measured quantity is what this policy class can *use*
and *pay for*, not the value of information in poker.

## Reproduce

```sh
make setup
make test      # unit + gate tests, no campaign
make smoke     # 180 deals, table A, five arms -> artifacts/smoke/ (<= 3 min, 1 core)
make full      # 2,700 blocks, two tables, sessions, summaries, figures (<= 45 min)
make verify    # independent recompute of the estimates and CIs from committed summaries
make report    # regenerate figures and reports/*.html from committed summaries
```

`make full` calibrates ms/hand on both tables first, recomputes the block count by the
preregistered rule, writes the projection into the manifest, and refuses to start if the
projection exceeds 40 minutes.

## Artifacts

`artifacts/summaries/*.csv` hold every number; `artifacts/figures/*.png` and
`reports/index.html` are generated only from them. `reports/scenario-browser.html` is the
interactive page: twelve precomputed scenarios, each viewed under `k = 0, 1, 2`.

## Limitations

Six fixed policies, no randomized bluffing, no bet-size deception, fixed 100 bb stacks reset
every hand, pot-limit only, one revealed opponent, Monte Carlo equity at 400 iterations.
A null means this policy class cannot act on the information, not that the information is
worthless. See `docs/method.md` and `ARTICLE.md` (threats to validity).

## License

MIT, Copyright (c) 2026 DimAss. Engine ported from
[dimassaa/texas-holdem-battle](https://github.com/dimassaa/texas-holdem-battle) at
`67c94d9`; see `NOTICE`.
