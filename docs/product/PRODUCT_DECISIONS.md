# Product decisions

<!-- INSTRUCTIONS: Keep entries concise, but with enough detail to understand the decision on its own later. Prefer a concrete example over explanation. Keep grounded facts to the few that drove the decision; leave out supporting detail. -->

## #1 — 2026-10-11 — Users work with transactions, not journal entries

**Category:** product
**Status:** accepted
**One-way door:** no
**Related:** #2; #2 (docs/BACKEND_IMPLEMENTATION_DECISIONS.md)

**Short description:** Bookkeeping is fully managed. Users bring in transactions (from Plaid, receipts, or bank statements) and can correct how a transaction is classified. They never create, edit, or delete journal entries — the system produces those. Why: the product does the bookkeeping for the user rather than asking them to know double-entry. Cost: a user who does know bookkeeping can't adjust the books directly.
**Short example:** A dinner is booked as groceries. The user changes the transaction's category to dining; the journal entries behind it update on their own.

**Grounded facts:**
- [verified] User's product call in this conversation.

## #2 — 2026-10-11 — Letting users edit journal entries directly

**Category:** product
**Status:** rejected
**One-way door:** no
**Related:** #1; #3 (docs/BACKEND_IMPLEMENTATION_DECISIONS.md)

**Short description:** Rejected in favor of #1: exposing journal entries for users to create and edit. That suits a product that teaches people bookkeeping by having them work with debits and credits, which is not the product we're building.
**Short example:** To fix a dinner booked as groceries, the user would change the account on one line and the category on both, keeping the lines balanced themselves.

**Grounded facts:**
- [verified] User's product call in this conversation.

## #3 — 2026-11-29 — Users never save queries; the tool remembers what their words mean

**Category:** product
**Status:** accepted
**One-way door:** no
**Related:** #4; docs/security/SECURITY_BACKLOGS.md SBL-2; docs/product/IDEAS.md (Charts from Saved Queries)

**Short description:** Users just ask questions. The server keeps each answer's
query, and Claude (or another agent) promotes one to a report on the user's
behalf when there's a signal: a phrase reused, a chart asked for, "every week".
It says so in one line, and reusing a report says which one. A report bundles
what the user calls it, the query, the chart spec, the cadence and the output;
every field but the query is optional. Later adjustments update the same report.
Why: users want to ask, not manage saved queries, but trends and scheduled runs
need the exact same query each time.
**Short example:** The user asks "how much non-essential spend this week?"
twice. Claude saves it as "non-essential". A week later, "show non-essential as
weekly bars" reuses it ("Using your 'non-essential' from Nov 29") and adds the
chart to it.

**Grounded facts:**
- [verified] User's product call in this conversation.
- [verified] Today's report definitions need the user to save one, and the SQL
  passes through the client between `analyze_financial_question` and
  `create_report_definition` (SBL-2).

## #4 — 2026-11-29 — Users save and pick reports themselves

**Category:** product
**Status:** rejected
**One-way door:** no
**Related:** #3

**Short description:** Rejected in favor of #3: the user says "save this
query", names it, and later picks it by name (today's report definitions).
Users don't think in saved queries; they expect the tool to remember what they
mean.
**Short example:** To see last week's non-essential spend again, the user must
recall saving a report called "Daily non-essential" and ask for it by name.

**Grounded facts:**
- [verified] User's product call in this conversation.
