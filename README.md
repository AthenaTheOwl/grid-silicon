# grid-silicon

Texas large loads had approval to draw 9,456 MW in September, October and November.
Their individual monthly peaks summed to 4,132 MW, then 5,115 MW, then 4,833 MW.
October's 983 MW rise gave back 282 MW in November. A planner using approved MW
alone would have missed both moves. ERCOT had paused approvals for large-load data centers after an August 3
letter from the governor. The overviews do not say how much of the flat total comes
from that. On December 18 ERCOT said it would [take requests again](https://www.ercot.com/services/comm/mkt_notices/M-E121826-01)
for loads that passed its Batch Zero check as base load. Watch the next monthly
overviews for a rise. [October overview, p. 9](https://www.ercot.com/files/docs/2026/11/17/ERCOT-Monthly-Operational-Overview-October-2026.pdf#page=9) · [November overview, p. 9](https://www.ercot.com/files/docs/2026/12/17/ERCOT-Monthly-Operational-Overview-November-2026.pdf#page=9)

## What it does

Run `python -m grid_silicon system-load --compare 2026-10 2026-11` or choose two
months in the dashboard. The twelve observations span December 2025 through
November 2026. Each load can reach its peak at a different
hour. The series includes all approved large loads. It cannot tell you a
specific data center's draw, its average utilization or ERCOT's coincident peak.

The separate project scorer runs on two illustrative monthly fixtures. Its
Lone Star campus combines queue status, permits, equipment and an energization
observation into a 0–100 score. ERCOT's December 3 notice limits location in
authorized data-center survey disclosures to county. Multiple projects can
share a county, so county alone cannot tie an ERCOT observation to this campus.
[ERCOT disclosure notice](https://www.ercot.com/services/comm/mkt_notices/M-B112026-02)

It refuses to fetch the live ERCOT portal, by the way. The portal wants terms
acceptance and API registration, which is a human's signature, not a script's. So
the tool waits for the form to be signed instead of pretending it already was.

## Try it

One command, no setup, no keys. It reads the committed report and prints the result:

```powershell
python -m grid_silicon show
```

```
grid-silicon — datacenter-load realness, 2026-06 (ERCOT)
Illustrative project fixture. Read ERCOT's published system observations with `system-load`.
1 project(s), ranked by phantom MW (announced minus observed-energized)

project                      county      announced  energized   phantom  realness  status
-----------------------------------------------------------------------------------------
Lone Star Compute Campus     Ellis          1200MW      360MW     840MW       61/100  planning_studies_approved

biggest gap: Lone Star Compute Campus in Ellis county — 840MW announced but not
yet energized (5 sourced evidence rows). realness 61/100.
```

Ranked by phantom MW, worst offender first. A project at the top of that list is an
announcement; a project at the bottom is a build.

The second report turns the static row into movement. Generate June, then compare
May against June:

```powershell
python -m grid_silicon ingest --iso ercot --month 2026-06 --dry-run
python -m grid_silicon compare --before reports/2026-05.jsonl --after reports/2026-06.jsonl
```

```
grid-silicon - month-over-month delta, 2026-05 -> 2026-06
1 overlapping project(s); total phantom delta -240MW

project                               energized            phantom         score  movement
------------------------------------------------------------------------------------------
Lone Star Compute Campus                +240MW            -240MW        +24pts  less phantom
```

## Live demo

`streamlit_app.py` is the same result as a page you can poke: the realness table,
the announced/energized/phantom split, the evidence per project, and a scorer you
can drive yourself: move the observed megawatts, advance the interconnection
status, watch the score climb from "mostly form" to "mostly real." It reads the
committed report. No network, no secrets.

```powershell
python -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

Live: deploy on [Streamlit Community Cloud](https://share.streamlit.io), new app,
repo `AthenaTheOwl/grid-silicon`, branch `main`, main file `streamlit_app.py`.

<!-- once deployed: [![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://<your-app>.streamlit.app) -->

## How it connects

grid-silicon is the data floor under the energy line. The others build on the same
project graph:

- [interconnect-alpha](https://github.com/AthenaTheOwl/interconnect-alpha): the
  survival model: probability a queued project ever reaches commercial operation.
- [site-atlas](https://github.com/AthenaTheOwl/site-atlas): the civic-data front
  end over the same queue.
- [ratepayer-exposure](https://github.com/AthenaTheOwl/ratepayer-exposure): what
  the buildout does to one household's power bill.
- [chip-supply-chain-map](https://github.com/AthenaTheOwl/chip-supply-chain-map) /
  [fab-risk-radar](https://github.com/AthenaTheOwl/fab-risk-radar), the silicon
  side of the same demand curve.

## Run it in full

```powershell
python -m grid_silicon ingest --iso ercot --month 2026-05 --dry-run   # writes reports/2026-05.jsonl
python -m grid_silicon validate
python -m pytest tests/ -q
```

`--dry-run` means "use the committed fixture." It still writes the output artifact.

## Method update

[October method update: Separate energized load from contractual capacity](docs/deliverable-load-states.md).

## Layout

```
src/grid_silicon/     parser, scorer, cli, validators
data/fixtures/ercot/  the committed ERCOT-shaped fixture
reports/*.jsonl       monthly phantom-vs-real rows and deltas
docs/                 method notes
schemas/  scripts/  tests/  specs/  decisions/
```

## License

MIT. See [LICENSE](LICENSE).
