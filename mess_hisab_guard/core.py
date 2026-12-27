# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Offline audit and settlement for a Bangladesh mess (shared-flat) khata.

The two rules this module enforces are the ones mess arguments come from:
meal bazaar is split by meal units actually eaten, fixed bills (rent,
electricity, wifi, gas, cook) are split per head / room share -- never mixed
into the meal rate. Everything is computed from the manager's own CSV
exports; no network, no account, no invented figures.
"""
from __future__ import annotations

import csv
import io
import statistics
from dataclasses import dataclass, field

FIXED_KEYWORDS = ("rent", "wifi", "electric", "current bill", "gas line",
                  "water", "cook", "khala", "maid", "cleaner", "internet",
                  "service charge", "security", "lift", "generator")
MEAL_KEYWORDS = ("rice", "chal", "fish", "mach", "meat", "murgi", "beef",
                 "vegetable", "shobji", "oil", "tel", "spice", "moshla",
                 "dal", "egg", "dim", "milk", "dudh", "flour", "atta",
                 "potato", "alu", "onion", "piyaj", "bazaar", "bazar",
                 "grocery", "feast", "biryani")
DEFAULT_WEIGHTS = {"breakfast": 0.5, "lunch": 1.0, "dinner": 1.0}


def _f(value, default=0.0):
    try:
        return float(str(value).strip().replace(",", ""))
    except (TypeError, ValueError, AttributeError):
        return default


def _rows(text):
    return [r for r in csv.DictReader(io.StringIO(text.strip())) if any(
        (v or "").strip() for v in r.values())]


@dataclass
class Member:
    name: str
    room_share: float = 1.0
    active_days: float | None = None


@dataclass
class MealRow:
    date: str
    member: str
    units: float
    guest_units: float = 0.0
    missing_slots: int = 0


@dataclass
class Expense:
    date: str
    payer: str
    amount: float
    category: str
    kind: str  # meal | fixed | feast
    participants: list = field(default_factory=list)
    paid_from: str = "fund"  # fund | own (own-cash is credited back)


@dataclass
class Deposit:
    date: str
    member: str
    amount: float
    method: str = "cash"
    trxid: str = ""


def parse_members(text):
    out = []
    for r in _rows(text):
        name = (r.get("member") or r.get("name") or "").strip()
        if not name:
            continue
        days = (r.get("active_days") or "").strip()
        out.append(Member(name, _f(r.get("room_share"), 1.0) or 1.0,
                          _f(days) if days else None))
    return out


def parse_meals(text, weights=None):
    w = dict(DEFAULT_WEIGHTS, **(weights or {}))
    out = []
    for r in _rows(text):
        member = (r.get("member") or r.get("name") or "").strip()
        if not member:
            continue
        if (r.get("units") or "").strip():
            out.append(MealRow((r.get("date") or "").strip(), member,
                               _f(r["units"]), _f(r.get("guest_meals"))))
            continue
        units, missing = 0.0, 0
        for slot in ("breakfast", "lunch", "dinner"):
            raw = (r.get(slot) or "").strip().lower()
            if raw == "":
                missing += 1
            elif raw in ("off", "no", "0", "0.0"):
                pass
            elif raw in ("half", "0.5"):
                units += w[slot] * 0.5
            elif raw in ("yes", "1", "1.0", "full"):
                units += w[slot]
            else:
                units += _f(raw) * w[slot]
        out.append(MealRow((r.get("date") or "").strip(), member, units,
                           _f(r.get("guest_meals")), missing))
    return out


def parse_expenses(text):
    out = []
    for r in _rows(text):
        kind = (r.get("kind") or r.get("type") or "meal").strip().lower()
        if kind not in ("meal", "fixed", "feast"):
            kind = "meal"
        parts = [p.strip() for p in (r.get("participants") or "").split(";")
                 if p.strip()]
        paid = (r.get("paid_from") or "fund").strip().lower()
        out.append(Expense((r.get("date") or "").strip(),
                           (r.get("payer") or r.get("member") or "").strip(),
                           _f(r.get("amount")),
                           (r.get("category") or "").strip(), kind, parts,
                           "own" if paid in ("own", "own_cash", "pocket")
                           else "fund"))
    return out


def parse_deposits(text):
    return [Deposit((r.get("date") or "").strip(),
                    (r.get("member") or r.get("name") or "").strip(),
                    _f(r.get("amount")),
                    (r.get("method") or "cash").strip().lower(),
                    (r.get("trxid") or "").strip())
            for r in _rows(text)
            if (r.get("member") or r.get("name") or "").strip()]


def _flag(flags, code, member, detail, amount=0.0):
    flags.append({"code": code, "member": member, "detail": detail,
                  "amount": round(amount, 2)})


def minimal_transfers(balances):
    """Greedy fewest-transfer settlement. Positive balance = receives."""
    debtors = sorted(([n, -b] for n, b in balances.items() if b < -0.005),
                     key=lambda x: -x[1])
    creditors = sorted(([n, b] for n, b in balances.items() if b > 0.005),
                       key=lambda x: -x[1])
    out, i, j = [], 0, 0
    while i < len(debtors) and j < len(creditors):
        pay = min(debtors[i][1], creditors[j][1])
        if pay > 0.005:
            out.append({"from": debtors[i][0], "to": creditors[j][0],
                        "amount": round(pay, 2)})
        debtors[i][1] -= pay
        creditors[j][1] -= pay
        if debtors[i][1] <= 0.005:
            i += 1
        if creditors[j][1] <= 0.005:
            j += 1
    return out


def audit(members, meals, expenses, deposits, days_in_month=30,
          fixed_prorate=True):
    names = [m.name for m in members]
    known = set(names)
    flags = []
    units = {n: 0.0 for n in names}
    guest = {n: 0.0 for n in names}
    seen_meal_rows = set()
    for row in meals:
        if row.member not in known:
            _flag(flags, "UNKNOWN_MEMBER", row.member,
                  "meal row for a name not in the member list")
            continue
        key = (row.date, row.member)
        if row.date and key in seen_meal_rows:
            _flag(flags, "DUPLICATE_MEAL_ROW", row.member,
                  f"two meal rows on {row.date}; both counted, verify")
        seen_meal_rows.add(key)
        if row.units < 0 or row.guest_units < 0:
            _flag(flags, "NEGATIVE_MEALS", row.member,
                  f"negative meal units on {row.date}")
        if row.missing_slots:
            _flag(flags, "BLANK_MEAL_SLOT", row.member,
                  f"{row.missing_slots} blank slot(s) on {row.date}: "
                  "blank is not meal-off, confirm before closing")
        units[row.member] += max(row.units, 0.0)
        guest[row.member] += max(row.guest_units, 0.0)
    max_units = days_in_month * 2.5
    for n in names:
        if units[n] + guest[n] > max_units:
            _flag(flags, "IMPOSSIBLE_MEAL_COUNT", n,
                  f"{units[n] + guest[n]:.1f} units exceeds the "
                  f"{max_units:.0f}-unit ceiling for {days_in_month} days")

    meal_total = fixed_total = feast_total = 0.0
    own_cash = {n: 0.0 for n in names}
    feast_share = {n: 0.0 for n in names}
    duty_days = {n: set() for n in names}
    meal_amounts = []
    for e in expenses:
        cat = e.category.lower()
        if e.amount <= 0:
            _flag(flags, "NONPOSITIVE_EXPENSE", e.payer,
                  f"{e.category or 'expense'} amount {e.amount:.2f} on {e.date}")
            continue
        if e.kind == "meal" and any(k in cat for k in FIXED_KEYWORDS):
            _flag(flags, "FIXED_IN_MEAL_RATE", e.payer,
                  f"'{e.category}' looks like a fixed bill but sits in the "
                  "meal bazaar; it inflates the meal rate", e.amount)
        if e.kind == "fixed" and any(k in cat for k in MEAL_KEYWORDS):
            _flag(flags, "MEAL_IN_FIXED", e.payer,
                  f"'{e.category}' looks like food but sits in fixed costs; "
                  "light eaters then subsidise heavy eaters", e.amount)
        if e.payer in known:
            if e.paid_from == "own":
                own_cash[e.payer] += e.amount
            if e.kind == "meal" and e.date:
                duty_days[e.payer].add(e.date)
        elif e.payer:
            _flag(flags, "UNKNOWN_PAYER", e.payer,
                  "expense paid by a name not in the member list", e.amount)
        if e.kind == "meal":
            meal_total += e.amount
            meal_amounts.append(e.amount)
        elif e.kind == "fixed":
            fixed_total += e.amount
        else:
            feast_total += e.amount
            parts = [p for p in e.participants if p in known] or names
            if e.participants and len(parts) < len(e.participants):
                _flag(flags, "FEAST_UNKNOWN_PARTICIPANT", e.payer,
                      "feast participant not in the member list", e.amount)
            for p in parts:
                feast_share[p] += e.amount / len(parts)
    if len(meal_amounts) >= 4:
        med = statistics.median(meal_amounts)
        for e in expenses:
            if e.kind == "meal" and med and e.amount > 3 * med:
                _flag(flags, "BAZAAR_SPIKE", e.payer,
                      f"bazaar {e.amount:.2f} on {e.date} is over 3x the "
                      f"median bazaar {med:.2f}; check for a typo or feast",
                      e.amount)

    deposited = {n: 0.0 for n in names}
    seen_trx, seen_dep = {}, set()
    for d in deposits:
        if d.member not in known:
            _flag(flags, "UNKNOWN_MEMBER", d.member,
                  "deposit for a name not in the member list", d.amount)
            continue
        if d.amount <= 0:
            _flag(flags, "NONPOSITIVE_DEPOSIT", d.member,
                  f"deposit amount {d.amount:.2f} on {d.date}")
            continue
        if d.trxid:
            if d.trxid in seen_trx:
                _flag(flags, "DUPLICATE_TRXID", d.member,
                      f"TrxID {d.trxid} already credited to "
                      f"{seen_trx[d.trxid]}; counted once only", d.amount)
                continue
            seen_trx[d.trxid] = d.member
        elif d.method in ("bkash", "nagad", "rocket"):
            _flag(flags, "MISSING_TRXID", d.member,
                  f"{d.method} deposit on {d.date} has no TrxID to verify",
                  d.amount)
        key = (d.date, d.member, round(d.amount, 2), d.method)
        if key in seen_dep and not d.trxid:
            _flag(flags, "POSSIBLE_DUPLICATE_DEPOSIT", d.member,
                  f"same amount/method twice on {d.date}; verify", d.amount)
        seen_dep.add(key)
        deposited[d.member] += d.amount

    total_units = sum(units.values()) + sum(guest.values())
    meal_rate = meal_total / total_units if total_units else 0.0
    if meal_total and not total_units:
        _flag(flags, "BAZAAR_WITHOUT_MEALS", "",
              "meal bazaar recorded but zero meal units; rate cannot be set",
              meal_total)

    weights = {}
    for m in members:
        w = m.room_share
        if fixed_prorate and m.active_days is not None:
            w *= min(max(m.active_days, 0), days_in_month) / days_in_month
            if m.active_days < days_in_month:
                _flag(flags, "PRORATED_FIXED_SHARE", m.name,
                      f"fixed share prorated for {m.active_days:.0f} of "
                      f"{days_in_month} active days")
        weights[m.name] = w
    total_w = sum(weights.values()) or 1.0

    duty_counts = {n: len(duty_days[n]) for n in names}
    if duty_counts and max(duty_counts.values()) - min(
            duty_counts.values()) >= 4:
        _flag(flags, "BAZAAR_DUTY_IMBALANCE", "",
              "bazaar duty days range from "
              f"{min(duty_counts.values())} to {max(duty_counts.values())}; "
              "rotate the rota next month")

    rows, balances = [], {}
    for m in members:
        n = m.name
        meal_cost = (units[n] + guest[n]) * meal_rate
        fixed_share = fixed_total * weights[n] / total_w
        cost = meal_cost + fixed_share + feast_share[n]
        credit = deposited[n] + own_cash[n]
        balance = credit - cost
        balances[n] = round(balance, 2)
        if units[n] == 0 and meal_total:
            _flag(flags, "ZERO_MEALS_FULL_FIXED", n,
                  "ate zero meals but still carries a fixed share; "
                  "confirm they lived in the mess this month")
        rows.append({
            "member": n, "meal_units": round(units[n], 2),
            "guest_units": round(guest[n], 2),
            "meal_cost": round(meal_cost, 2),
            "fixed_share": round(fixed_share, 2),
            "feast_share": round(feast_share[n], 2),
            "total_cost": round(cost, 2),
            "deposited": round(deposited[n], 2),
            "own_cash_bazaar": round(own_cash[n], 2),
            "balance": round(balance, 2),
            "verdict": ("RECEIVE" if balance > 0.005 else
                        "PAY" if balance < -0.005 else "SETTLED"),
            "bazaar_duty_days": duty_counts[n],
        })
    leak = round(sum(balances.values()), 2)
    if leak < -0.01:
        _flag(flags, "FUND_DEFICIT", "",
              f"deposits plus own-cash fall {-leak:.2f} taka short of "
              "total cost; collect before closing the month", -leak)
    elif leak > 0.01:
        _flag(flags, "FUND_SURPLUS", "",
              f"{leak:.2f} taka remains in the mess fund; return it or "
              "carry it into next month explicitly", leak)
    return {
        "days_in_month": days_in_month,
        "meal_rate": round(meal_rate, 4),
        "total_meal_units": round(total_units, 2),
        "meal_bazaar_total": round(meal_total, 2),
        "fixed_total": round(fixed_total, 2),
        "feast_total": round(feast_total, 2),
        "rounding_leak": leak,
        "members": rows,
        "transfers": minimal_transfers(balances),
        "flags": flags,
        "summary": {
            "members": len(names),
            "flags": len(flags),
            "flag_codes": sorted({f["code"] for f in flags}),
            "total_to_collect": round(
                -sum(b for b in balances.values() if b < 0), 2),
            "total_to_return": round(
                sum(b for b in balances.values() if b > 0), 2),
        },
    }
