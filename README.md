<p align="center"><img src="assets/banner.svg" alt="mess-hisab-guard banner" width="100%"></p>

<h1 align="center">mess-hisab-guard</h1>

<p align="center"><strong>Close the mess month fairly: meal rate by units eaten, fixed bills per head, deposits verified — from your own khata CSVs, fully offline.</strong></p>

<p align="center">
<img src="https://img.shields.io/badge/license-MIT-blue" alt="License: MIT">
<img src="https://img.shields.io/github/actions/workflow/status/abusamet/mess-hisab-guard/ci.yml?branch=main&label=CI" alt="CI">
<img src="https://img.shields.io/badge/version-0.1.0-informational" alt="Version 0.1.0">
<img src="https://img.shields.io/badge/python-3.9%2B-blue" alt="Python 3.9+">
<img src="https://img.shields.io/badge/PRs-welcome-brightgreen" alt="PRs Welcome">
</p>

## Why This Exists

Ask anyone who has lived in a Bangladeshi mess what causes the month-end
argument: it is the hisab. Somebody ate more meals, somebody paid more
bazaar, a wifi bill quietly landed inside the meal rate, the same bKash
deposit got written twice, and a blank slot in the khata became a dispute
about whether someone ate at all.

Full mess-management apps exist, but they ask every member to install an
app and trust a server with the ledger. mess-hisab-guard is the opposite:
a dependency-free audit tool the manager runs on the CSV export they
already have. It enforces the two rules every fair hisab depends on —
**meal bazaar split by meal units eaten, fixed bills split per head** —
and flags every row that breaks them before money changes hands.

## Key Features

- **Meal rate done right** — total meal bazaar ÷ total meal units;
  breakfast counts half a unit, guest meals are charged to the host,
  blank slots are flagged (blank is not meal-off).
- **Fixed costs kept separate** — rent, electricity, wifi, gas and cook
  pay split per head, by room share, and prorated for members who joined
  or left mid-month.
- **Misclassification flags** — a wifi bill inside the meal bazaar
  (`FIXED_IN_MEAL_RATE`) or rice inside fixed costs (`MEAL_IN_FIXED`)
  is caught by category keywords in English and Banglish.
- **Deposit verification** — duplicate bKash/Nagad/Rocket TrxIDs are
  credited once and flagged; mobile-money deposits without a TrxID are
  flagged; own-cash bazaar is credited back, fund bazaar is not.
- **Feast handling** — a feast pool splits only among its participants.
- **Sanity checks** — duplicate meal rows, impossible meal counts,
  bazaar spikes over 3× the median, unknown members/payers, bazaar-duty
  imbalance, fund deficit/surplus.
- **Settlement output** — per-member PAY / RECEIVE / SETTLED verdicts and
  a minimal set of member-to-member transfers, in English or Bangla
  text, JSON, or CSV, with a `--strict` exit code for automation.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture diagram" width="100%"></p>

Four CSVs (members, meals, expenses, deposits) feed one pure audit
function; it returns member settlements, flags, and transfers. The CLI is
a thin renderer over that report, so an AI agent or a spreadsheet script
can import the same logic.

## Quick Start

No dependencies; Python 3.9 or newer.

```bash
git clone https://github.com/abusamet/mess-hisab-guard.git
cd mess-hisab-guard
python3 -m mess_hisab_guard demo
```

Verified output:

```text
Mess hisab audit
Meal rate: 66.08 taka/unit | Total meals: 227.0 | Meal bazaar: 15000.00 | Fixed costs: 15000.00 | Feast: 2400.00

Member          meals  Total cost  Deposit+own bazaar     Balance  verdict
Rafi             72.0     9843.42             9000.00     -843.42  PAY
Nayeem           65.0     9380.87             9000.00     -380.87  PAY
Tanvir           60.0     9050.47            11000.00     1949.53  RECEIVE
Sakib            30.0     4125.24             4500.00      374.76  RECEIVE

Settlement transfers:
  Rafi -> Tanvir: 843.42 taka
  Nayeem -> Tanvir: 380.87 taka

Flags (2):
  [PRORATED_FIXED_SHARE] Sakib: fixed share prorated for 15 of 30 active days
  [FUND_SURPLUS] : 1100.00 taka remains in the mess fund; return it or carry it into next month explicitly
```

Audit your own month (see `examples/` for the exact columns):

```bash
python3 -m mess_hisab_guard audit \
  --members examples/members.csv --meals examples/meals.csv \
  --expenses examples/expenses.csv --deposits examples/deposits.csv \
  --lang bn --strict
python3 -m mess_hisab_guard demo --format json
python3 -m unittest discover -s tests -v
```

### Input columns

| File | Columns |
| --- | --- |
| members.csv | `member, room_share, active_days` |
| meals.csv | `member, units, guest_meals` — or daily `date, member, breakfast, lunch, dinner, guest_meals` with `yes/half/off` |
| expenses.csv | `date, payer, amount, category, kind (meal/fixed/feast), participants (; separated, feast only), paid_from (fund/own)` |
| deposits.csv | `date, member, amount, method, trxid` |

## Agentic Prompts & Automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — a ready-to-use
  system prompt that turns an AI assistant into a fair mess-hisab helper
  that never invents a row.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) —
  the month-end closing workflow, including strict-mode gating and
  posting the Bangla summary to the mess group.

## Limitations

- This is an audit and settlement tool, not a live app: it does not sync
  members' phones, send reminders, or move money.
- Category keyword checks are heuristic; a creatively named expense can
  still be misclassified without a flag. The manager confirms every flag.
- Sample data is fictional. Never commit a real ledger or TrxID.
- Not published on PyPI; install from source.

## Roadmap

- Carry-forward balance column for the next month's opening row.
- Bazar-duty rota generator for the coming month.
- Optional per-member statement export (one CSV per member).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Fictional test data only.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abu Samet Ibna Haque.
