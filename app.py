"""Local order and profit ledger."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from html import escape
import re
import sqlite3
from urllib.parse import parse_qsl, urlencode

from localweb import HIDDEN, serve

PERIODS = {"month": "This month", "last": "Last month", "all": "All time"}
AMOUNTS = {"gross": "Revenue", "fee": "Fees", "cost": "Item cost", "shipping": "Shipping"}
ALL_DATES = (date.min, date.max)


def initialize(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS orders(
            channel TEXT, reference TEXT, day TEXT, gross INTEGER, fee INTEGER,
            cost INTEGER, shipping INTEGER, confirmed INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(channel, reference))""")
        if "confirmed" not in {column[1] for column in db.execute("PRAGMA table_info(orders)")}:
            db.execute("ALTER TABLE orders ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0")


def record(db, order, edit=None):
    channel, reference, day = (order.get(k, "").strip() for k in ("channel", "reference", "day"))
    if not (1 <= len(channel) <= 50 and 1 <= len(reference) <= 80):
        raise ValueError("Enter a channel and order reference.")
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Enter an order date in YYYY-MM-DD format.")
    amounts = []
    for key in AMOUNTS:
        value = order.get(key, "").strip()
        if not re.fullmatch(r"\d{1,9}(?:\.\d{1,2})?", value):
            raise ValueError(f"{AMOUNTS[key]} must be a nonnegative amount with no more than two decimal places.")
        amounts.append(int(Decimal(value) * 100))
    values = (channel, reference, day, *amounts, order.get("confirmed") == "1")
    try:
        with db:
            if edit is None:
                db.execute("""INSERT INTO orders (channel,reference,day,gross,fee,cost,shipping,confirmed)
                              VALUES (?,?,?,?,?,?,?,?)""", values)
            elif not db.execute("""UPDATE orders SET channel=?,reference=?,day=?,gross=?,fee=?,cost=?,shipping=?,
                                   confirmed=? WHERE rowid=?""", (*values, edit)).rowcount:
                raise KeyError(edit)
    except sqlite3.IntegrityError as e:
        raise ValueError("That order reference already exists in this channel.") from e


def summary(db, bounds=ALL_DATES):
    return db.execute("""SELECT channel, count(*), sum(gross), sum(fee), sum(cost+shipping),
        sum(gross-fee-cost-shipping) FROM orders WHERE day BETWEEN ? AND ?
        GROUP BY channel ORDER BY channel COLLATE NOCASE""", tuple(map(str, bounds))).fetchall()


def money(value):
    cents = abs(value)
    return f"{'-' if value < 0 else ''}${cents // 100:,}.{cents % 100:02}"


def page_options(path):
    route, _, query = path.partition("?")
    if route != "/":
        raise KeyError(path)
    params = dict(parse_qsl(query))
    period = params.get("period")
    return period if period in PERIODS else "month", params.get("view") == "channels", params


def date_bounds(period):
    if period == "all":
        return ALL_DATES
    month = date.today().replace(day=1)
    if period == "last":
        month = (month - timedelta(days=1)).replace(day=1)
    return month, month.replace(day=monthrange(month.year, month.month)[1])


def page_url(period, channels=False, **options):
    query = {}
    if period != "month":
        query["period"] = period
    if channels:
        query["view"] = "channels"
    query.update(options)
    return "/?" + urlencode(query) if query else "/"


def submit(db, path, form):
    period, _, params = page_options(path)
    record(db, form, params.get("edit"))
    first, last = date_bounds(period)
    if not first <= date.fromisoformat(form["day"].strip()) <= last:
        period = "all"
    return page_url(period) + "#orders"


def choice(label, url, active):
    current = ' aria-current="true"' if active else ""
    return f'<a href="{escape(url)}"{current}>{label}</a>'


def table(headers, rows):
    return '<div class="scroll" tabindex="0" role="region" aria-labelledby="order-title"><table><thead><tr>' + "".join(
        f'<th scope="col">{heading}</th>' for heading in headers
    ) + "</tr></thead><tbody>" + "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    ) + "</tbody></table></div>"


def sale_form(db, period, channels, edit):
    channel, reference, day, gross, fee, cost, shipping, confirmed = "", "", date.today(), None, 0, 0, 0, False
    if edit is not None:
        row = db.execute("""SELECT channel,reference,day,gross,fee,cost,shipping,confirmed
                            FROM orders WHERE rowid=?""", (edit,)).fetchone()
        if row is None:
            raise KeyError(edit)
        channel, reference, day, gross, fee, cost, shipping, confirmed = row

    fields = {}
    for (name, label), cents in zip(AMOUNTS.items(), (gross, fee, cost, shipping)):
        value = "" if cents is None else f"{cents // 100}.{cents % 100:02}"
        fields[name] = (f'<label>{label}<input required type="number" name="{name}" id="{name}" value="{value}" '
                        'min="0" max="999999999.99" step=".01" inputmode="decimal"></label>')
    action = page_url(period, edit=edit) if edit is not None else page_url(period)
    preview = "—" if gross is None else money(gross - fee - cost - shipping)
    return f'''<form class="editor" id="sale-form" method="post" action="{escape(action)}">
      {HIDDEN}<h2>{"Edit sale" if edit is not None else "Add a sale"}</h2>
      <div class="sale-fields">
        <label>Channel<input name="channel" value="{escape(channel)}" placeholder="e.g. Etsy" required maxlength="50" autofocus></label>
        <label>Order reference<input name="reference" value="{escape(reference)}" required maxlength="80"></label>
        <label>Sale date<input type="date" name="day" value="{day}" required></label>
        {fields["gross"]}
      </div>
      <fieldset><legend>Costs</legend>
        <div class="cost-fields">{fields["fee"]}{fields["cost"]}{fields["shipping"]}</div>
        <label class="check"><input type="checkbox" name="confirmed" value="1" {"checked" if confirmed else ""}>
          I’ve checked all costs, including any zeros.</label>
        <p class="hint">Until you check this, profit is marked as estimated.</p>
      </fieldset>
      <div class="editor-footer">
        <div><span class="muted" id="preview-label">{"Profit preview" if confirmed else "Estimated profit preview"}</span>
          <output for="gross fee cost shipping" aria-labelledby="preview-label">{preview}</output></div>
        <div class="actions"><a class="button secondary" href="{escape(page_url(period, channels))}#orders">Cancel</a>
          <button class="button primary">{"Save changes" if edit is not None else "Save sale"}</button></div>
      </div>
    </form>
    <script>
    const editor = document.querySelector('#sale-form');
    const amount = new Intl.NumberFormat('en-US', {{style: 'currency', currency: 'USD'}});
    editor.addEventListener('input', () => {{
      const values = ['gross', 'fee', 'cost', 'shipping'].map(key => editor.elements[key]);
      editor.querySelector('output').value = values.every(field => field.validity.valid)
        ? amount.format(values.reduce((net, field, i) =>
            net + Math.round(field.valueAsNumber * 100) * (i === 0 ? 1 : -1), 0) / 100) : '—';
      document.getElementById('preview-label').textContent = editor.elements.confirmed.checked
        ? 'Profit preview' : 'Estimated profit preview';
    }});
    </script>'''


def render(db, path):
    period, channels, params = page_options(path)
    bounds = date_bounds(period)
    orders = db.execute("""SELECT rowid,day,channel,reference,gross,gross-fee-cost-shipping,confirmed
                          FROM orders WHERE day BETWEEN ? AND ? ORDER BY day DESC,rowid DESC""",
                        tuple(map(str, bounds))).fetchall()
    unconfirmed = sum(not order[-1] for order in orders)
    estimated_channels = {order[2] for order in orders if not order[-1]}
    estimate = '<span class="estimate">Estimated</span>'
    editor_open = "add" in params or "edit" in params
    editor = sale_form(db, period, channels, params.get("edit")) if editor_open else ""
    period_links = "".join(choice(label, page_url(key, channels), key == period) for key, label in PERIODS.items())
    views = choice("Sales", page_url(period) + "#orders", not channels)
    views += choice("By channel", page_url(period, True) + "#orders", channels)

    if not orders:
        has_orders = db.execute("SELECT 1 FROM orders LIMIT 1").fetchone()
        empty_title = "No sales in this period" if has_orders else "No sales yet"
        next_step = ('Try <a href="/?period=all">All time</a> to see older sales.' if has_orders
                     else "Add a sale to start tracking what you keep.")
        history = f'<div class="empty"><h3>{empty_title}</h3><p>{next_step}</p></div>'
    elif channels:
        history = table(("Channel", "Sales", "Revenue", "Profit"), [
            (escape(channel), str(count), money(gross), money(profit) + (estimate if channel in estimated_channels else ""))
            for channel, count, gross, _, _, profit in summary(db, bounds)
        ])
    else:
        history = table(("Date", "Channel", "Order", "Revenue", "Profit"), [
            (day, escape(channel),
             f'<a class="order-link" href="{escape(page_url(period, edit=rowid))}#sale-form" '
             f'aria-label="Edit order {escape(reference)} on {escape(channel)}">{escape(reference)}</a>',
             money(gross), money(profit) + ("" if confirmed else estimate))
            for rowid, day, channel, reference, gross, profit, confirmed in orders
        ])

    add_url = escape(page_url(period, channels, add=1))
    add = "" if editor_open else f'''<a class="button primary" href="{add_url}#sale-form">
      <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16"><path d="M8 3v10M3 8h10"
        fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>Add sale</a>'''
    note = ("Includes 1 sale with unchecked costs." if unconfirmed == 1 else
            f"Includes {unconfirmed} sales with unchecked costs.")
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Channel Ledger</title><link rel="stylesheet" href="/style.css"></head><body>
    <header class="masthead"><div class="shell"><a href="/" class="brand">Channel Ledger</a><span>USD</span></div></header>
    <main class="shell">
      <div class="page-title"><div><h1>Sales ledger</h1>
        <p>Track sales and see what you keep after costs.</p></div>{add}</div>
      <section class="overview" aria-labelledby="overview-title">
        <div class="section-head"><h2 id="overview-title">Overview</h2>
          <nav class="choices" aria-label="Sales period">{period_links}</nav></div>
        <dl class="totals">
          <div><dt>Revenue</dt><dd>{money(sum(row[4] for row in orders))}</dd></div>
          <div><dt>Profit {estimate if unconfirmed else ""}</dt>
            <dd>{money(sum(row[5] for row in orders))}</dd>
            {f'<dd class="note">{note}</dd>' if unconfirmed else ""}</div>
        </dl>
      </section>
      {editor}
      <section id="orders" class="orders" aria-labelledby="order-title">
        <div class="section-head"><h2 id="order-title">{"Channel breakdown" if channels else "Recent sales"}</h2>
          <nav class="choices" aria-label="Ledger view">{views}</nav></div>
        {history}
      </section>
    </main></body></html>'''


if __name__ == "__main__":
    serve(8762, "ledger.sqlite3", initialize, render, submit)
