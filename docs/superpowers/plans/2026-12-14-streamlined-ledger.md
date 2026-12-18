# Streamlined Ledger Implementation Plan

> **For agentic workers:** Use executing-plans to implement and verify each task inline.

**Goal:** Make Channel Ledger a one-screen tool for recording sales and understanding profit.

**Architecture:** Keep the local WSGI server and SQLite ledger. Render filter, view, and editor states on `/`; use browser JavaScript only for the live profit preview.

**Tech Stack:** Python 3.10+, SQLite, HTML, CSS, JavaScript.

**Spec:** The approved one-screen proposal in the conversation.

## Global Constraints

Keep existing sales and USD accounting. No dependencies, external integrations, or new product surfaces.

## Review Focus

- A preexisting database keeps its rows and does not silently assume costs were checked.
- Editing a sale changes the original row; a duplicate reference in the same channel leaves both rows unchanged.
- An unconfirmed zero counts toward an estimate, not confirmed profit.
- The same period applies to both totals and table views.
- An empty period still offers a clear way to add a sale or view older sales.

## Tasks

- [x] In `test_app.py`, test `initialize(db)` against the legacy schema, `submit(db, path, form)` against an editable sale and duplicate keys, and `render(db, path)` against orders in and out of the selected period. Run `python -B -m unittest` and confirm the new tests fail for missing behavior.
- [x] In `app.py`, add the confirmation column in place, reuse validation for edits, and render the filtered ledger and inline editor. In `localweb.py`, pass the query string to the callbacks. Run the suite again.
- [x] In `style.css`, retain the dark palette and lime action while simplifying the layout. Verify the empty state, add/edit flow, live profit, and table views in the browser with a test database. Update `README.md`.
