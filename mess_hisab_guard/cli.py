# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Command line interface for mess-hisab-guard."""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from .core import (audit, parse_deposits, parse_expenses, parse_meals,
                   parse_members)

DEMO = {
    "members": "member,room_share,active_days\nRafi,1,\nNayeem,1,\nTanvir,1,\nSakib,1,15\n",
    "meals": ("member,units,guest_meals\nRafi,70,2\nNayeem,65,0\n"
              "Tanvir,60,0\nSakib,30,0\n"),
    "expenses": (
        "date,payer,amount,category,kind,participants,paid_from\n"
        "2026-12-02,Rafi,4200,rice and oil,meal,\n"
        "2026-12-06,Nayeem,3800,fish and vegetables,meal,\n"
        "2026-12-11,Tanvir,3600,meat and spices,meal,\n"
        "2026-12-18,Rafi,3400,dal egg potato,meal,\n"
        "2026-12-01,Rafi,12000,house rent,fixed,\n"
        "2026-12-05,Nayeem,1000,wifi,fixed,\n"
        "2026-12-20,Tanvir,2000,electricity,fixed,,own\n"
        "2026-12-24,Rafi,2400,biryani feast,feast,Rafi;Nayeem;Tanvir\n"),
    "deposits": (
        "date,member,amount,method,trxid\n"
        "2026-12-01,Rafi,9000,bkash,DEMO1001\n"
        "2026-12-01,Nayeem,9000,bkash,DEMO1002\n"
        "2026-12-01,Tanvir,9000,nagad,DEMO1003\n"
        "2026-12-16,Sakib,4500,cash,\n"),
}

BN = {
    "title": "মেস হিসাব অডিট", "rate": "মিল রেট", "units": "মোট মিল",
    "bazaar": "মিল বাজার", "fixed": "ফিক্সড খরচ", "feast": "ফিস্ট",
    "member": "সদস্য", "cost": "মোট খরচ", "credit": "জমা+নিজের বাজার",
    "balance": "ব্যালেন্স", "flags": "সতর্কতা", "transfers": "লেনদেন",
    "none": "কোনো সতর্কতা নেই",
}
EN = {
    "title": "Mess hisab audit", "rate": "Meal rate", "units": "Total meals",
    "bazaar": "Meal bazaar", "fixed": "Fixed costs", "feast": "Feast",
    "member": "Member", "cost": "Total cost", "credit": "Deposit+own bazaar",
    "balance": "Balance", "flags": "Flags", "transfers": "Settlement transfers",
    "none": "No flags",
}


def render_text(report, lang="en"):
    t = BN if lang == "bn" else EN
    lines = [
        t["title"],
        f"{t['rate']}: {report['meal_rate']:.2f} taka/unit | "
        f"{t['units']}: {report['total_meal_units']:.1f} | "
        f"{t['bazaar']}: {report['meal_bazaar_total']:.2f} | "
        f"{t['fixed']}: {report['fixed_total']:.2f} | "
        f"{t['feast']}: {report['feast_total']:.2f}",
        "",
        f"{t['member']:<14}{'meals':>7}{t['cost']:>12}{t['credit']:>20}"
        f"{t['balance']:>12}  verdict",
    ]
    for m in report["members"]:
        credit = m["deposited"] + m["own_cash_bazaar"]
        lines.append(
            f"{m['member']:<14}{m['meal_units'] + m['guest_units']:>7.1f}"
            f"{m['total_cost']:>12.2f}{credit:>20.2f}"
            f"{m['balance']:>12.2f}  {m['verdict']}")
    lines += ["", f"{t['transfers']}:"]
    lines += [f"  {x['from']} -> {x['to']}: {x['amount']:.2f} taka"
              for x in report["transfers"]] or ["  -"]
    lines += ["", f"{t['flags']} ({len(report['flags'])}):"]
    lines += [f"  [{f['code']}] {f['member']}: {f['detail']}"
              for f in report["flags"]] or [f"  {t['none']}"]
    return "\n".join(lines)


def render_csv(report):
    buf = io.StringIO()
    fields = list(report["members"][0].keys()) if report["members"] else []
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(report["members"])
    return buf.getvalue().strip()


def _read(path):
    return Path(path).read_text(encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="mess-hisab-guard",
        description="Audit a Bangladesh mess khata: meal rate, fixed-cost "
                    "split, deposits and month-end settlement.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("demo", "audit"):
        p = sub.add_parser(name)
        p.add_argument("--format", choices=("text", "json", "csv"),
                       default="text")
        p.add_argument("--lang", choices=("en", "bn"), default="en")
        p.add_argument("--days", type=int, default=30)
        p.add_argument("--no-prorate", action="store_true",
                       help="split fixed costs without active-day prorating")
        p.add_argument("--strict", action="store_true",
                       help="exit 2 when any audit flag is raised")
        if name == "audit":
            p.add_argument("--members", required=True)
            p.add_argument("--meals", required=True)
            p.add_argument("--expenses", required=True)
            p.add_argument("--deposits", required=True)
    args = parser.parse_args(argv)
    src = DEMO if args.command == "demo" else {
        "members": _read(args.members), "meals": _read(args.meals),
        "expenses": _read(args.expenses), "deposits": _read(args.deposits)}
    report = audit(parse_members(src["members"]), parse_meals(src["meals"]),
                   parse_expenses(src["expenses"]),
                   parse_deposits(src["deposits"]),
                   days_in_month=args.days,
                   fixed_prorate=not args.no_prorate)
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.format == "csv":
        print(render_csv(report))
    else:
        print(render_text(report, args.lang))
    return 2 if (args.strict and report["flags"]) else 0


if __name__ == "__main__":
    sys.exit(main())
