# Channel Ledger · Online Seller Tracker

With Python 3.10+, run `python app.py` and open http://127.0.0.1:8762. Choose **Add sale** to log revenue, fees, item cost and shipping. All amounts are USD. Costs default to zero; confirm them once checked so the ledger knows the profit is no longer an estimate.

The overview and sales list default to **This month**. Switch periods to find older sales, choose **By channel** to compare marketplaces, or select an order reference to edit it.

No dependencies or external integrations. Use channel names consistently. The same order reference can exist in different channels, but not twice in one. Existing sales stay in `ledger.sqlite3`; their costs are treated as unchecked until confirmed. Back up the file with the app stopped. Run `python -B -m unittest` to check profit math, order validation, edits and filters.
