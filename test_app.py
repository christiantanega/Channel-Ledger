import sqlite3
import unittest
from datetime import date, timedelta

import app


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db)
        self.order = dict(channel="Etsy", reference="A-1", day="2026-05-02",
                          gross="20.01", fee="2.02", cost="10.00", shipping="1.50")

    def test_channel_profit_including_losses(self):
        app.record(self.db, self.order)
        app.record(self.db, dict(self.order, reference="A-2", gross="0"))
        app.record(self.db, dict(self.order, channel="Direct"))
        self.assertEqual(app.summary(self.db), [
            ("Direct", 1, 2001, 202, 1150, 649), ("Etsy", 2, 2001, 404, 2300, -703)])

    def test_rejects_duplicate_channel_reference(self):
        app.record(self.db, self.order)
        with self.assertRaises(ValueError):
            app.record(self.db, self.order)
        self.assertEqual(len(app.summary(self.db)), 1)

    def test_invalid_money_and_dates_leave_ledger_empty(self):
        for patch in [dict(fee="0.001"), dict(cost="-3"), dict(day="2026-02-30"), dict(gross="NaN")]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                app.record(self.db, dict(self.order, **patch))
        self.assertEqual(app.summary(self.db), [])

    def test_upgrade_keeps_existing_orders_as_estimates(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("""CREATE TABLE orders(channel TEXT, reference TEXT, day TEXT, gross INTEGER,
                   fee INTEGER, cost INTEGER, shipping INTEGER, PRIMARY KEY(channel, reference))""")
        db.execute("INSERT INTO orders VALUES ('Etsy','Legacy order','2026-01-01',1000,0,0,0)")
        app.initialize(db)
        app.initialize(db)
        page = app.render(db, "/?period=all")
        self.assertIn("Legacy order", page)
        self.assertIn("Estimated", page)
        self.assertIn("$10.00", page)

    def test_edit_updates_original_order_and_confirms_zero_costs(self):
        app.record(self.db, self.order)
        new_order = dict(self.order, reference="Corrected", fee="0", cost="0", shipping="0", confirmed="1")
        self.assertEqual(app.submit(self.db, "/?period=all&edit=1", new_order), "/?period=all#orders")
        self.assertEqual(self.db.execute("SELECT reference,fee,cost,shipping,confirmed FROM orders").fetchall(),
                         [("Corrected", 0, 0, 0, 1)])
        self.assertNotIn("Estimated", app.render(self.db, "/?period=all"))

    def test_duplicate_edit_leaves_both_orders_unchanged(self):
        app.record(self.db, self.order)
        second = dict(self.order, reference="A-2")
        app.record(self.db, second)
        with self.assertRaises(ValueError):
            app.submit(self.db, "/?edit=1", second)
        self.assertEqual(self.db.execute("SELECT reference FROM orders ORDER BY rowid").fetchall(),
                         [("A-1",), ("A-2",)])

    def test_date_filter_applies_to_sales_and_channels(self):
        first = date.today().replace(day=1)
        app.record(self.db, dict(self.order, day=str(first), reference="Current order"))
        app.record(self.db, dict(self.order, day=str(first - timedelta(days=1)), channel="Older channel"))
        current = app.render(self.db, "/")
        self.assertIn("Current order", current)
        self.assertNotIn("Older channel", current)
        self.assertIn("$6.49", current)
        channels = app.render(self.db, "/?period=last&view=channels")
        self.assertIn("Older channel", channels)
        self.assertNotIn("Current order", channels)
        self.assertIn("$20.01", channels)
