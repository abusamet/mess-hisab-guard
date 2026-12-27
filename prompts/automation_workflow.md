# Automation workflow: month-end mess closing

1. Export the month's khata to `members.csv`, `meals.csv`, `expenses.csv`
   and `deposits.csv` (see `examples/` for the exact columns).
2. Run the audit in strict mode so no flag slips through:

   ```bash
   python -m mess_hisab_guard audit --members members.csv --meals meals.csv \
     --expenses expenses.csv --deposits deposits.csv --strict
   ```

3. Fix or confirm every flag with the members: blank meal slots, duplicate
   TrxIDs, fixed bills sitting in the meal bazaar, bazaar spikes.
4. Re-run with `--format json` and archive the report with the month name.
5. Post the Bangla summary (`--lang bn`) to the mess group and collect the
   PAY balances; return or explicitly carry forward any fund surplus.
6. Rotate the bazaar duty rota if `BAZAAR_DUTY_IMBALANCE` was flagged.

Agent variant: an AI agent with shell access can run steps 2-5 on a
schedule on the last day of the month, but a human manager must confirm
flag resolutions and every money transfer.
