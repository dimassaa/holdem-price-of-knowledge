"""The scenario browser: twelve precomputed cells, not a re-plot of the result.

The message is "the same scenario is not worth the same to every style". Each
scenario is a fixed public state; for k = 0, 1, 2 the browser shows every
policy's action, the equity the policy could see, its threshold, and the
pot-odds line. All numbers are computed here with the production oracle and
policies, then inlined as JSON into one HTML file with no external requests.

``fig07_equity_shift.png`` is the static fallback and is drawn from the same
``explorer.json``.
"""

from pathlib import Path
import html
import json

from pokervoi.belief import Observation, PublicView, make_oracle
from pokervoi.cards import card_id
from pokervoi.policies import STYLE_ORDER, for_name
from pokervoi.ranges import required_equity

SPADES, HEARTS, DIAMONDS, CLUBS = 0, 1, 2, 3
SEED = 20261129

STYLE_FACTOR = {
    "Tight": 1.15, "Loose": 0.9, "Passive": 1.0, "Aggressive": 1.05,
    "Mathematician": 1.0, "Adaptive": 1.05,
}
STYLE_FLOOR = {
    "Tight": 0.60, "Loose": 0.35, "Passive": 0.40, "Aggressive": 0.45,
    "Mathematician": 0.45, "Adaptive": 0.45,
}

# Twelve fixed cells: made hands, draws, air, and one dominated pair.
_SCENARIO_SPECS = [
    ("Aces on a dry king-high flop", (14, SPADES), (14, HEARTS), (13, DIAMONDS, 7, CLUBS, 2, SPADES)),
    ("Top pair, weak kicker", (13, SPADES), (9, HEARTS), (13, DIAMONDS, 7, CLUBS, 2, SPADES)),
    ("Flush draw, no pair", (14, SPADES), (11, SPADES), (13, SPADES, 7, SPADES, 2, HEARTS)),
    ("Open-ended straight draw", (9, HEARTS), (8, CLUBS), (13, DIAMONDS, 7, CLUBS, 6, SPADES)),
    ("Gutshot and overcards", (14, HEARTS), (12, CLUBS), (13, DIAMONDS, 10, CLUBS, 7, SPADES)),
    ("Set on a two-tone board", (7, SPADES), (7, HEARTS), (7, DIAMONDS, 13, DIAMONDS, 2, SPADES)),
    ("Two pair on a wet board", (13, HEARTS), (12, HEARTS), (13, DIAMONDS, 12, SPADES, 9, HEARTS)),
    ("Underpair to the board", (5, SPADES), (5, HEARTS), (13, DIAMONDS, 10, CLUBS, 7, SPADES)),
    ("Overcards, no draw", (14, HEARTS), (13, CLUBS), (9, DIAMONDS, 7, CLUBS, 2, SPADES)),
    ("Bottom pair, ace kicker", (2, HEARTS), (14, CLUBS), (13, DIAMONDS, 7, CLUBS, 2, SPADES)),
    ("Combo draw on a paired board", (11, SPADES), (10, SPADES), (9, SPADES, 9, HEARTS, 3, SPADES)),
    ("Air on a monotone board", (14, HEARTS), (5, CLUBS), (9, SPADES, 7, SPADES, 2, SPADES)),
]


def _public(board, pot, to_call) -> PublicView:
    max_raise = pot + 2 * to_call
    return PublicView(
        board=tuple(board), street=1, pot=pot, to_call=to_call, own_commitment=0,
        stacks=(1800,) * 6, live=(True,) * 6, seat=0, button=0, n_live=6,
        history=(), legal=frozenset({"fold", "call", "raise"}),
        min_raise_to=to_call + 2, max_raise_to=max_raise,
    )


def _observation(hole, board, public) -> Observation:
    return Observation(
        hole=tuple(hole), board=tuple(board), street=max(1, len(board) - 2),
        pot=public.pot, to_call=public.to_call, own_commitment=0,
        stacks=public.stacks, live=public.live, seat=0, button=0, n_live=6,
        history=(), legal=public.legal, min_raise_to=public.min_raise_to,
        max_raise_to=public.max_raise_to,
    )


def _known_cards(hole, board):
    used = set(hole) | set(board)
    candidates = [card_id(12, SPADES), card_id(9, HEARTS), card_id(11, DIAMONDS)]
    return [c for c in candidates if c not in used][:2]


def build_explorer(seed: int = SEED) -> dict:
    """Compute every browser cell with the production oracle and policies."""
    scenarios = []
    for index, (name, r1, s1, board_spec) in enumerate(_SCENARIO_SPECS):
        hole = (card_id(*r1), card_id(*s1))
        board = tuple(card_id(rank, suit) for rank, suit in zip(board_spec[0::2], board_spec[1::2]))
        public = _public(board, pot=120, to_call=40)
        known = _known_cards(hole, board)
        cells = {}
        for k in (0, 1, 2):
            this_known = tuple(known[:k]) if k else ()
            oracle = make_oracle(public, (seed, index, 1, 0, 0), this_known, 1 if k else -1)
            equity = oracle.equity(hole, board, 5)
            obs = _observation(hole, board, public)
            styles = {}
            for style in STYLE_ORDER:
                action = for_name(style).act(obs, oracle)
                threshold = required_equity(oracle, obs, STYLE_FLOOR[style], STYLE_FACTOR[style])
                styles[style] = {
                    "action": action.kind,
                    "amount": int(action.amount),
                    "equity": round(equity, 4),
                    "threshold": round(threshold, 4),
                    "pot_odds": round(oracle.pot_odds(), 4),
                }
            cells[f"k{k}"] = styles
        scenarios.append({
            "name": name,
            "hole": [int(c) for c in hole],
            "board": [int(c) for c in board],
            "known": [int(c) for c in known],
            "k": cells,
        })

    # Static fallback curve: the first scenario's equity against 1..5 opponents.
    first = scenarios[0]
    hole = tuple(first["hole"])
    board = tuple(first["board"])
    public = _public(board, pot=120, to_call=40)
    known = tuple(first["known"])
    curve = {"n_opp": [1, 2, 3, 4, 5], "k0": [], "k1": [], "k2": []}
    for k, key in ((0, "k0"), (1, "k1"), (2, "k2")):
        this_known = known[:k] if k else ()
        oracle = make_oracle(public, (seed, 0, 1, 0, 0), this_known, 1 if k else -1)
        for n_opp in curve["n_opp"]:
            curve[key].append(round(oracle.equity(hole, board, n_opp), 4))
    return {"scenarios": scenarios, "equity_curve": curve,
            "palette": "Okabe-Ito", "note": "precomputed cells; no campaign result"}


_CSS = """
:root { --ink:#111; --muted:#555; --accent:#0072B2; --pos:#009E73; --neg:#D55E00; }
body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 52rem;
       color: var(--ink); line-height: 1.45; padding: 0 1rem; background:#fff; }
h1 { font-size: 1.35rem; } h2 { font-size: 1rem; margin-top: 1.5rem; }
label { font-weight: 600; }
select, input { font: inherit; }
fieldset { border: 1px solid #ccc; padding: .6rem .8rem; margin: .8rem 0; }
table { border-collapse: collapse; width: 100%; margin-top: .8rem; font-size: .92rem; }
th, td { text-align: left; padding: .35rem .5rem; border-bottom: 1px solid #ddd; }
th { font-weight: 600; }
.pos { color: var(--pos); } .neg { color: var(--neg); }
.muted { color: var(--muted); font-size: .9rem; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
"""

_JS = """
const data = JSON.parse(document.getElementById('scenario-data').textContent);
const scen = document.getElementById('scenario');
const table = document.getElementById('cells');
const summary = document.getElementById('summary');
data.scenarios.forEach((s, i) => {
  const o = document.createElement('option'); o.value = String(i);
  o.textContent = s.name; scen.appendChild(o);
});
function render() {
  const s = data.scenarios[Number(scen.value)];
  const k = document.querySelector('input[name="k"]:checked').value;
  const cells = s.k[k];
  const rows = ['<tr><th>policy</th><th>action</th><th>equity seen</th>' +
                '<th>threshold</th><th>pot odds</th></tr>'];
  for (const [style, c] of Object.entries(cells)) {
    rows.push(`<tr><td>${style}</td><td>${c.action}` +
      `${c.amount ? ' ' + c.amount : ''}</td><td>${c.equity.toFixed(4)}</td>` +
      `<td>${c.threshold.toFixed(4)}</td><td>${c.pot_odds.toFixed(4)}</td></tr>`);
  }
  table.innerHTML = rows.join('');
  summary.textContent = `${s.name}, ${k.replace('k', 'k = ')}: ` +
    `equity ${cells[Object.keys(cells)[0]].equity.toFixed(4)} against five live opponents.`;
}
scen.addEventListener('change', render);
document.querySelectorAll('input[name="k"]').forEach(r => r.addEventListener('change', render));
render();
"""


def render_html(data: dict) -> str:
    """One self-contained file; no external requests, no web fonts."""
    payload = json.dumps(data, separators=(",", ":"))
    options = "".join(
        f'<option value="{i}">{html.escape(s["name"])}</option>'
        for i, s in enumerate(data["scenarios"])
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scenario browser — the price of knowledge</title>
<style>{_CSS}</style>
</head>
<body>
<h1>Scenario browser</h1>
<p class="muted">Twelve precomputed cells. The same scenario is not worth the same to
every style: the table shows each policy's action, the equity it could see, the
threshold it compares against, and the pot-odds line. This is a browser of
precomputed cells, not a re-plot of the campaign result.</p>
<p><label for="scenario">Scenario</label>
<select id="scenario">{options}</select></p>
<fieldset>
<legend>Revealed cards</legend>
<label><input type="radio" name="k" value="k0" checked> none</label>
<label><input type="radio" name="k" value="k1"> one</label>
<label><input type="radio" name="k" value="k2"> two</label>
</fieldset>
<p id="summary" class="muted" aria-live="polite"></p>
<table id="cells"></table>
<p class="muted">A revealed card shifts the posterior; whether that changes the
decision depends on where the policy's threshold sits. Static fallback:
<code>fig07_equity_shift.png</code>. No external requests; works from
<code>file://</code>.</p>
<script type="application/json" id="scenario-data">{payload}</script>
<script>{_JS}</script>
</body>
</html>
"""


def build_explorer_files(out_dir) -> tuple[Path, Path]:
    """Write ``explorer.json`` and ``scenario-browser.html`` under ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = build_explorer()
    json_path = out / "explorer.json"
    json_path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    html_path = out / "scenario-browser.html"
    html_path.write_text(render_html(data), encoding="utf-8")
    return json_path, html_path


def check_html(path) -> list[str]:
    """Return a list of contract violations; empty means the page is valid."""
    path = Path(path)
    problems = []
    if not path.is_file():
        return [f"{path} is missing"]
    text = path.read_text(encoding="utf-8")
    if len(text.encode("utf-8")) >= 200 * 1024:
        problems.append("file is 200 KB or larger")
    for needle in ("http://", "https://", "src=\"//", "@import", "<link"):
        if needle in text:
            problems.append(f"external reference: {needle}")
    for needle in ('id="scenario-data"', "<label", "<select", 'type="radio"',
                   "<table", "prefers-reduced-motion", "file://"):
        if needle not in text:
            problems.append(f"missing {needle}")
    marker = '<script type="application/json" id="scenario-data">'
    if marker in text:
        payload = text.split(marker, 1)[1].split("</script>", 1)[0]
        try:
            data = json.loads(payload)
            if len(data.get("scenarios", [])) != 12:
                problems.append("expected 12 scenarios")
        except json.JSONDecodeError as exc:
            problems.append(f"inline JSON does not parse: {exc}")
    return problems
