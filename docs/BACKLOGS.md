# Backlogs

Deferred engineering work. Code that's affected carries a `TODO` pointing back
to the entry by its id.

> **Naming (2026-11-12):** "raw transaction" (`raw_transactions`,
> `RawTransaction`) is now "source transaction" (`source_transactions`,
> `SourceTransaction`), and the grouping called "purchase" is now
> "transaction" (`transactions`, `Transaction`). Older entries keep their
> original wording.

## BL-1 — Bank account id doesn't follow changed last 4 / type / institution

**Added:** 2026-10-04
**Related:** docs/PLAID_INTEGRATION_DECISIONS.md #3

**Problem:** A `BankAccount` id is `<institution>:<account_type>:<last4>`. If any
of those change for an account we've already saved (e.g. a reissued credit
card), the next Plaid link/sync builds a different id for the same
`plaid_account_id`. The `UNIQUE` constraint on `plaid_account_id` rejects it, so
the account is reported under `skipped` and keeps its stale values.

**Proposed fix:** either rename the account to the new id with `ON UPDATE CASCADE`
on every column referencing it, or switch the id to a UUID and match Plaid
accounts by `plaid_account_id` (which avoids id changes altogether).

## BL-2 — No way to attach a bank account to a skipped Plaid account

**Added:** 2026-10-04
**Related:** BL-1

**Problem:** A Plaid account skipped at link/sync (unsupported type, no last 4,
or an id clash) has no `BankAccount`, so syncing any of its transactions fails.
There's no tool to create a `BankAccount` for it (with its `plaid_account_id`)
so the sync can proceed.

**Proposed fix:** a tool to create a `BankAccount` for a given Plaid account.

## BL-3 — No way for a user to unlink a bank

**Added:** 2026-10-05

**Problem:** There's no MCP tool or CLI command to remove a linked Plaid item.
`delete_plaid_item` exists in `bank_link/plaid_item_db.py` but only tests call
it, so the only way to unlink today is deleting from the database directly.

**Proposed fix:** an `unlink_bank` tool that calls Plaid's `/item/remove` (so
the access token is revoked, not just forgotten locally) and then deletes the
item.

**Decided 2026-11-23 — unlink means stop syncing, not erase:**
- `unlink_bank(bank_name)` finds the item (`find_linked_bank`), asks the user
  to confirm ("Stop syncing Acme Bank? Its history stays."), calls
  `/item/remove` (revokes access, stops billing), then soft-deletes the item:
  a new `plaid_items.removed_at` column (shared with BL-5), not a delete.
  Lookups skip removed items, so it leaves `list_linked_banks` and sync.
- Kept: the bank accounts (only their Plaid columns are cleared; they stay in
  their journals), every synced transaction, its classification and receipt
  matches, and the journal entries.
- The trigger that clears the accounts' Plaid columns fires on delete today;
  it must fire when `removed_at` is set (same change as BL-5).
- Unlink before any DB wipe: `/item/remove` needs the access token, so items
  whose token was wiped can only be removed by Plaid support.
- Re-linking an unlinked bank: later (BL-5 case 1).

## BL-5 — Re-linking an already-linked bank isn't handled correctly

**Added:** 2026-10-05
**Related:** BL-1, BL-3, BL-4

**Problem:** A user may link a bank that's already linked (e.g. the connection
broke and needs a fresh login). Today the new item is saved, all its accounts
are skipped as id clashes, and its sync fails. Re-linking should instead
replace the old connection, which means reconciling three things:

- **Accounts:** the new link's accounts match existing rows by id
  (`institution:type:last4`) and take them over (update `plaid_item_id` /
  `plaid_account_id`). Only an id repeated within one Plaid response is a real
  clash.
- **Plaid item:** every link gets a new `item_id`, so the old item can't be
  matched directly — an old item left with no accounts after the takeover has
  been replaced and should be removed (BL-3).
- **Raw transactions:** the new link issues new transaction ids, so existing
  rows must be matched or replaced rather than saved again (BL-4).

**Proposed fix:** do the three above together; Plaid's "update mode"
(re-authenticating the same item, keeping all ids) is the alternative for the
broken-connection case.

**Update 2026-11-10 — hit in practice, blocks syncing:** re-linking Chase made
the new connection's checking account clash with the existing
`chase:checking:<last4>` row (still tied to the old Plaid account id), so the
account was skipped and the sync saved no raw transactions. Fixing only the
account would re-save every transaction under new ids (BL-4), so do all three
together. Priority: right after the receipt manual test.

**Note 2026-11-14:** a re-link's new Plaid ids must be attached to the
existing transaction (or its source transaction updated) before matching runs;
otherwise they look unmatched and matching may pair them with a receipt
(match_receipts_and_bank_transactions only looks at unmatched transactions).

**Update 2026-11-18 — most re-links become update mode:** logging in again,
adding accounts and dropping accounts go through Plaid's update mode on the
existing item (same item, cursor and ids; this PR, with `link_bank(bank_name)`
routing to it). A new item for an already-linked bank is then needed only in
these edge cases:

1. **The item no longer exists at Plaid:** deleted with `/item/remove` (e.g.
   our future unlink, BL-3) or in Plaid's consumer portal; Plaid returns
   `ITEM_NOT_FOUND` and update mode can't revive it.
2. **Access revoked at the bank and update mode can't restore it:** some
   banks and error types need a new link; which ones is to be found from the
   error codes.
3. **The same bank under a different login** (e.g. a joint account under a
   partner's login): a genuinely new item, not a re-link. The check after
   Link must compare accounts (type and last 4), not just the bank, so it
   isn't blocked. Its accounts don't overlap, so no cutover applies.

Until this is built, cases 1 and 2 behave as today: the new item's accounts
clash and are skipped, and that bank's sync saves nothing. Nothing is
corrupted or duplicated.

**Decided design for cases 1 and 2:**
- The accounts take over the new item's `plaid_item_id` / `plaid_account_id`;
  the old `plaid_items` row is deleted. The item stays internal: to the user
  it's "reconnected".
- Cutover: new-item rows posted more than 7 days before the old item's last
  successful sync are skipped; the old rows stand.
- In the 7-day window (plus every old row still pending): pair new and old
  rows strictly (account, posting date, amount, description, pending). A pair
  is unchanged at the bank: the old row takes the new Plaid id and updates in
  place, keeping its transaction, classification, receipt match and
  rejections. Leftover new rows are saved new.
- Leftover old Plaid rows (changed or gone at the bank) are deleted with
  their journal entries. A transaction left with no source is deleted with its
  classification, even a user-set one. A receipt stays and is re-matched on
  the next sync; if matching misses (ambiguous, or a large correction), both
  are booked: an accepted risk, see BL-20. Rejections involving deleted rows
  stop applying. The user is told which classified or matched charges were
  affected.
- Order: sync -> match -> classify -> delete leftover old rows -> book, so
  classification reuse copies from the old rows before they go.
- TODO: smarter leftover pairing (e.g. same account and date, changed amount
  or name) to save some leftovers from deletion.

**Update 2026-11-22 — update mode built** (feature/transaction-matching;
PLAID_INTEGRATION_DECISIONS.md #5, #6): `update_bank_link`; `link_bank(bank_name)`
routes an already-linked bank before Link; after Link, a new item with the
same accounts as a linked one is removed at Plaid. Edge case 3 works (accounts
are compared). Still open: cases 1 and 2 (the cutover), marked `TODO(BL-5)`
in `resolve_duplicate_link`, which today tells the user it isn't supported yet.

Changes to the design above:
- The old `plaid_items` row isn't deleted. It's soft-deleted with a new
  `removed_at` column, and lookups skip removed items.
- Old source transactions keep the old item's `plaid_item_id`: a true record
  of where they came from. Rows paired with new ones move to the new item.
- The trigger that unlinks bank accounts (`trg_plaid_items_unlink_bank_accounts`)
  fires on delete today; it must fire when `removed_at` is set instead.
- Plaid's "removed" list on the new item never covers the old rows (they have
  the old item's ids). **Not decided:** whether unpaired old rows are deleted
  (as above) or kept and flagged for the user; decide when building this.

## BL-6 — Skill for the end-to-end Plaid flow

**Added:** 2026-10-06

**Problem:** Going from a bank to journal entries takes several separate tool
calls across two MCP servers, with choices in between (which journal, which
accounts), and nothing ties them together.

**Proposed fix:** a skill that runs the whole flow: link bank → sync bank
transactions → create or pick a journal → sync journal entries.

## BL-7 — Classification runs inside the sync call

**Added:** 2026-10-13
**Related:** docs/DISTRIBUTION_CHANNEL_DECISIONS.md #11

**Problem:** `sync_bank_transactions` classifies every unclassified
transaction before returning. A first sync with a lot of history means one
long tool call that a client may time out, and on a remote server work
shouldn't outlive the request.

**Proposed fix:** event-driven syncing (Plaid webhook → queue → workers) or a
workflow engine running sync → classify → book with built-in retries. The
classify function is already a self-contained, safe-to-repeat unit of work,
so only its trigger changes.

## BL-8 — Plaid's original transaction payload isn't kept

**Added:** 2026-10-13

**Problem:** A raw transaction keeps only the fields we map from Plaid; the rest
of Plaid's response (counterparties, location, payment details, …) is dropped,
so nothing can be re-derived from it later.

**Proposed fix:** store Plaid's full transaction JSON alongside the raw
transaction (and the file path for receipts and statements).

## BL-10 — Users can't correct classifications or set override rules

**Added:** 2026-11-04
**Related:** BL-9; docs/BACKEND_IMPLEMENTATION_DECISIONS.md #17

**Problem:** Users fix bookkeeping by correcting a raw transaction's
classification, not by editing entries (decision #17), but none of that path
exists:

- No tool sets a user classification. `ClassifiedBy.USER` exists and is kept
  across syncs (flagged `needs_user_review` if the source changes) and reused
  for matching transactions, but nothing creates one.
  (`categorize_transaction`, an old tool on the legacy model, was removed
  2026-12-02.)
- `needs_user_review` is set but nothing lists or resolves it.
- No way to say "always classify transactions like this as …".

**Direction so far:**

1. Correct one raw transaction → rewrite its own journal lines (found by
   `raw_transaction_id`); journals pick it up since they're read from
   `journal_lines`. Later similar transactions follow the correction.
2. Override rules as natural-language context from the user, e.g. "whenever
   ~$13.50 goes out to Foo Store, it's my lunch — classify it as dining".
   Rules are passed to the classification AI call with the transactions.
   When a rule clearly matches a recurring transaction (same description,
   amount, direction), apply it without an AI call. Rules apply to new
   transactions only; booked entries aren't rewritten.

**To decide (deep dive):** which wins when a correction and a rule disagree;
matched transfers (reclassifying one side splits the pair); how review of
`needs_user_review` works. For natural-language rules: the AI no longer gets
amounts (only direction), so rules that mention an amount need the amount
sent again for matching transactions, or matched locally first; which rules
go into each call (all, or only ones relevant to the batch); how users list
and edit rules across sessions (stored in the DB, listing asks before sharing).

**Update 2026-11-04 — rules are free-form text, applied by the backend:**

- A rule is any free-form text from the user, e.g. "$13.50 at Foo Store on
  Tuesdays is lunch — classify as dining" or "Zelle to Jane is rent". It can
  mention merchant, amount or range, day or date, account, direction, and set
  the account, category or counterparty.
- Rejected: a Claude Code skill or MD file that the assistant reads and applies
  before calling an MCP tool. The assistant would have to see every
  transaction's description, amount and date on every sync (raw data through
  the assistant), and a skill only works in Claude Code, not other MCP clients.
- Chosen direction: rules are stored server-side (DB, or a file in the secrets
  folder) and included in the backend's classification AI call with the
  transactions. Data goes only where classification already sends it, and
  every sync applies the rules.
- Contradictions are checked when a rule is added: `add_classification_rule`
  makes one AI call comparing the new rule with existing ones and returns
  conflicts or overlaps for the user to resolve (replace, keep both, reword).
  Listing rules asks before sharing.
- Open: rules about amounts, dates or weekdays need the AI to see the amount
  and date again (removed on 2026-11-04). Options: send them only when rules
  exist, or send day of week and a rounded amount instead.

**Update 2026-11-05 — person-to-person payments need the user's intent:**

- Zelle, Venmo, Cash App and PayPal payments to or from a person go to
  `unclassified`, always flagged for review. One payment can be a loan, a loan
  repaid, a refund, rent, or a purchase from a person (e.g. used furniture),
  and nothing in the data tells them apart.
- Only the user knows the intent, so review is how these get resolved: list the
  flagged transactions, the user says what each was (e.g. "loan repaid" ->
  `loans_receivable`), and the correction rewrites its journal lines.
  Recurring ones become rules ("Zelle to Jane is rent").
- A loan repaid only balances if the loan itself was booked to
  `loans_receivable`, so both legs may need correcting.
- Zelle memos ("for couch") would help, but Plaid usually doesn't return them;
  the user supplies that context.
- Transactions classified before `unclassified` existed (e.g. a repayment
  booked as `other_income`) aren't reclassified by a sync; they need a
  correction or a one-off reclassify.

**Priority:** do this right after the current pass of fixing classifications
on real transactions, before the next sync.

**Update 2026-11-12:** the classification lives on the transaction
(update_transaction). User corrections to other fields found after saving are a
user override on the transaction, never an edit to a source transaction
(BACKEND_IMPLEMENTATION_DECISIONS.md #20).

## BL-11 — Refunds aren't linked to their purchases

**Added:** 2026-11-05
**Related:** BL-10; docs/BACKEND_IMPLEMENTATION_DECISIONS.md #5, #12

**Problem:** A refund is classified on its own, so the AI guesses its account
and category from the description and direction alone (and can get it wrong,
e.g. `other_income`). Nothing links it to the purchase it reverses, so there's
no way to see a purchase's cost after refunds. Plaid gives no such link.

**Proposed fix:** link a refund to its purchase, like transfer matching
(`raw_transactions/match_transfers.py`), but without merging entries: a refund
is its own event and stays its own entry, booked as a credit to the purchase's
expense account. Store the link on the refund (e.g. `refund_of` on
`raw_transactions`) and copy the purchase's counter account and category.

- Candidates: same bank account, same normalized counterparty, money in dated
  after the purchase and within N days (e.g. 90), amount equal to or less than
  the purchase (partial refunds).
- Several candidates: link the one exact amount match if there's exactly one;
  otherwise don't link (like transfer ties, decision #12).
- Limits: one refund for several items, or several partial refunds, won't
  match by amount.
- Later: list purchases still waiting on a refund; let a user correction
  (BL-10) set or clear the link.

## BL-12 — analyze's failures don't say what's missing from the question

**Added:** 2026-11-05
**Related:** SBL-1

**Problem:** When analyze can't answer, the assistant gets one of a few fixed
messages (a rejection, or "Couldn't answer this question"). They don't say
what to change, e.g. which period, or which merchant was meant.

**Proposed fix:**
- A `needs_clarification` rejection with a question back to the user (e.g.
  "Which period: October, or the last 30 days?"), written by the SQL model.
  It runs before any SQL, so nothing can leak.
- Plain messages per error type (e.g. no matching transactions vs. a broken
  query), chosen from the error's type, never its text.
- One automatic retry that gives the SQL model the error type, not the text:
  the text can contain journal data, and the SQL model's calls go to Anthropic.
- Narrow the `technical_query` rule if everyday words that are also column
  names (category, account, description) cause false rejections.

## BL-13 — Some spending lines get no category

**Added:** 2026-11-08
**Related:** BL-10; ROADMAP #3 (Ollama for classification)

**Problem:** Booking sometimes puts a transaction on an expense account but
leaves its category empty, so analyze's category answers show it as null
("Uncategorized"). Example: a restaurant charge booked to
non_essential_expense with category null. Cause not checked yet.

**Proposed fix:** require a category on every expense line when classifying
(fall back to the closest default category, or book to 'unclassified' for
review). Handle it in the Ollama classification work.


## BL-14 — No tools to manage bank accounts outside Plaid

**Added:** 2026-11-10
**Related:** BL-1, BL-9; BACKEND_IMPLEMENTATION_DECISIONS.md #18

**Problem:** No tool adds a bank account outside Plaid (the legacy
`create_account` / `list_accounts` were removed 2026-12-02, BL-9). An account
not linked through Plaid (e.g. a debit card used only on receipts)
can't be added, so `upload_receipt` can't book to it.

**Proposed fix:**
- `create_bank_account(institution_name, account_type, last4, display_name?)`
- `list_bank_accounts()`: lists all accounts (drop the "Plaid only" wording).
- `update_bank_account(id, display_name)`: rename only; changing institution,
  type or last 4 changes the id (BL-1).
- `delete_bank_account(id)`: only if no transactions use it and it's in no
  journal; otherwise raise and say why.

**Priority:** right after BL-5.

## BL-19 — Avoid AI cost on re-syncs and re-uploaded receipts

**Added:** 2026-11-11
**Related:** BL-7, BL-15

**Problem:** AI calls cost money, and some flows may repeat them for nothing:
- Plaid re-sync with no changes: classification runs on every unclassified
  transaction, so ones that failed or were skipped before are sent to the AI
  (and the web search) again on every sync.
- Re-uploading the same receipt: the image is read by the AI (OCR) before
  anything checks whether it was already uploaded.

**Proposed fix:**
- Audit every AI and web-search call (classification, OCR, analyze) for when
  it can repeat without new data; add a test per flow that a no-change re-run
  makes no AI call.
- Plaid: classify only transactions added or changed in this sync, plus a
  capped retry for earlier failures (e.g. retry count / last tried at).
- Receipts, before OCR: a hash of the file's bytes (SHA-256), stored on the
  receipt's raw transaction; the same file again is skipped with no AI call.
  A re-taken photo of the same receipt has different bytes: catch it after
  OCR with BL-15's matching (same account, date, total, merchant), which
  still costs one OCR call. A perceptual image hash could catch near-identical
  photos without OCR; worth trying if re-takes are common.

**Note 2026-11-14:** until then, a re-uploaded receipt never matches (its bank
transaction is already matched), so it's counted twice.

## BL-20 — The receipt consent prompt can't fix misread values

**Added:** 2026-11-12
**Related:** BACKEND_IMPLEMENTATION_DECISIONS.md #20; BL-19

**Problem:** `upload_receipt`'s prompt is accept/decline only. If OCR misread a
value (total, date, merchant), the user can only decline.

**Proposed fix:** make the prompt a form prefilled with the OCR result (date,
counterparty, total, tax, tip, card last 4), so the user checks both what's
shared and that the values are right, edits any field, then approves. The
corrected values are what's saved. Values stay between the user and the server;
the assistant doesn't see them. First check that Claude Code shows the
prefilled values (MCP elicitation defaults).

**Note 2026-11-22 (revisit when building):** the form also shows the bank
charge the receipt matched, before merging. Yes merges; "not this charge,
keep separate" calls `reject_match`, so nothing is merged and nothing needs
splitting.
The form can't cover a receipt uploaded before its bank charge: the charge
arrives in a later sync, which merges them without asking. Undoing a wrong
merge there needs a `split_transaction` the user can call, which moves the
receipt into its own transaction, unbooks both and records the rejection.
That is possibly a separate BL; it isn't built because nothing calls it yet.
The BL-5 cutover makes the same kind of merge: a receipt whose bank row was
replaced is re-matched on the next sync, without a form. If that re-match is
wrong, it's undone the same way (the possible split BL).

## BL-21 — No way to delete (or stop tracking) a bank account

**Added:** 2026-11-18
**Related:** BL-2, BL-3, BL-14

**Problem:** Nothing deletes a bank account, and the database refuses it while
the account has transactions or is in a journal (foreign keys, no ON DELETE).

**Options to align on:**
- **Delete with history:** remove its source transactions, transactions and
  journal entries (receipts included). A transfer's entry spans two accounts,
  so the whole entry goes and the other side is booked again alone.
- **Archive:** keep the account and its history; sync skips its transactions
  and nothing new is booked.

**Also align on delete -> sync -> re-create:** after a delete or archive, a
sync must skip that account's transactions instead of failing (today a Plaid
account with no bank account fails the sync, BL-2), then ask whether to
re-create it. On re-create (or un-archive): reset the item's sync cursor and
sync from the start. Same item, same Plaid ids, so existing rows update in
place, and no duplicates.

## BL-22 — Tools that take a Plaid item id could take a bank name

**Added:** 2026-11-22
**Related:** PLAID_INTEGRATION_DECISIONS.md #6; BL-3

**Problem:** `link_bank` takes a bank name, but `update_bank_link` and other
item tools take an `item_id`, so the assistant has to look it up with
`list_linked_banks` first.

**Proposed fix:** audit the tools that take an `item_id` and decide which
could take a bank name instead (via `find_linked_bank`; an ambiguous name
asks which one).

## BL-23 — Bank statements and Plaid transactions for the same purchase aren't matched

**Added:** 2026-11-22
**Related:** BL-15, BL-14

**Problem:** matching only pairs receipts with Plaid transactions. If a
statement is uploaded for an account that's also linked through Plaid, each
purchase is saved by both and booked twice.

**Proposed fix (options):** match statement rows to Plaid rows (same
account, posting date and amount); or refuse a statement for dates a
linked account already covers.

**Update 2026-12-02:** statement upload was removed (BL-9); statements need
rebuilding as source transactions first. For reference, the old Chase parser
and statement sync are in commit `21ccab5`
(`src/balanceai_backend/parsers/chase.py`,
`src/balanceai_backend/helpers/journal_entry_helper.py`).

## BL-24 — Use cases aren't each checked by a test

**Added:** 2026-11-22
**Related:** docs/product/USE_CASES.md

**Problem:** docs/product/USE_CASES.md lists what a user does and what to
expect (R1–R9, P1, L1–L10). Most are covered piece by piece by unit tests
(matching, merging, routing), but no test follows a use case's steps from
start to finish, so the cases and the code can drift apart.

**Proposed fix:**
- Review the use cases with the user (missing or wrong ones); reviewed ones
  move from "Not reviewed" to "Reviewed".
- One test per use case, named after its id (e.g. `test_r2_receipt_then_sync_merges`),
  following its steps through the tools:
  - unit tests (in-memory DB, Plaid and the AI faked) where that's enough:
    R1–R9, P1, L1–L10;
  - integration tests only where the real AI matters (e.g. R8's redo of an AI
    classification after a merge).
- When a use case is added or changed, its test changes with it.

## BL-25 — Finishing Plaid Link after the tool stops waiting loses the link

**Added:** 2026-11-23
**Related:** BL-3, PLAID_INTEGRATION_DECISIONS.md #5

**Problem:** `link_bank` and `update_bank_link` wait up to 5 minutes for the
user to finish on Plaid's page. If the user finishes later (e.g. stepped away),
nobody claims the result: the bank isn't saved, the user has to link again,
and Plaid may keep (and bill) the unclaimed connection. Closing the page also
isn't an exit to Plaid, so the tool waits the full time unless the user presses
Esc.

**Options to think through later:** a longer wait in the tool call; or
finishing the link after the tool call returns (e.g. in the background); or
both. Weigh: whether the assistant is blocked meanwhile, cancelling, client
timeouts, and a server restart mid-wait.

## BL-26 — Two orphaned Production Plaid items need removing

**Added:** 2026-11-23
**Related:** BL-3

**Problem:** Two Production items (called `foo` and `bar` here; their real ids
stay out of the repo) were linked and claimed, but their access tokens were
lost when the DB was wiped. Nothing here can use or remove them, and Plaid may
keep billing for them. `/item/remove` needs the access token, so no tool can
remove them; my.plaid.com needs an account we don't have.

**How they were found:**
1. dashboard.plaid.com → Logs, environment Production.
2. Filter for `/item/public_token/exchange`: each successful call is a claimed
   item (its `item_id` is in the response).
3. For each of those `item_id`s, look for an `/item/remove` call. The ones
   without one are still live: `foo` and `bar`.

**Fix:** a Plaid support ticket (from the Dashboard) asking them to remove
`foo` and `bar` and stop billing, since the access tokens were lost.
Optionally, remove BalanceAI/Plaid from the bank's connected apps meanwhile.
To avoid this again: unlink (BL-3) before any DB wipe.

## BL-27 — Reports must be saved by the user, and aren't safe

**Added:** 2026-11-29
**Related:** docs/product/PRODUCT_DECISIONS.md #3, #4; SBL-2; USE_CASES U1, U2,
U5, U7, U8; IDEAS (Charts from Saved Queries)

**Problem:** A report definition only exists if the user asks to save one and
later picks it by name (#4, rejected). The SQL passes through the client from
`analyze_financial_question` to `create_report_definition`, so what's saved may
not be what ran, and getting it means approving the rows too. Saved SQL runs on
the read-write connection and writes a CSV anywhere without asking (SBL-2).

**Proposed fix (#3), keeping today's four report tools** (direction agreed;
the tool signatures below are a draft, not agreed yet):
- `analyze_financial_question`: first checks saved reports (its LLM sees their
  names, terms and questions, never rows) and reuses one's SQL with the new
  dates if it fits; else reuses the SQL of an identical earlier question not
  marked wrong; else writes new SQL. Logs every query that runs, whether or
  not the user approves sharing the rows. Returns `query_id`, `report_used`
  (Claude says "Using your 'fun money' from Nov 30") and `repeated`.
- `create_report_definition(query_id, name, terms?)`: takes a `query_id`, not
  SQL, so no SQL passes through the client. The same name updates that report.
- `list_report_definitions`: shows names, terms and queries.
- `generate_report`: already runs on the read-only connection and exports only
  to the exports folder (SBL-2, fixed 2026-12-04); keep that.
- `delete_report_definition`: unchanged ("forget fun money").
- Later: a chart spec (Vega-Lite) and a cadence on a report.

**When to save (decided 2026-11-30):**
- Log every answered query (question, SQL, time; no rows). Promote to a report
  only on a signal. Not saving is cheap (it can be promoted later); saving the
  wrong thing isn't (it gets reused for a question it doesn't fit).
- Signals: the user names it ("call this fun money"), wants it again ("every
  week"), refines it ("exclude gas"), asks for an output ("chart this"), or asks
  the same query shape (dates stripped) 3 times on different days. Not: one-off
  lookups, sub-questions of a larger analysis, answers the user said were wrong.
- Repetition is detected on the server; naming, intent and refinement by Claude.
- Claude says it in one line ("Saved as 'fun money'"), doesn't ask; switch to
  asking if that's too noisy. A similar existing report is updated, not
  duplicated. "Forget fun money" undoes it.
- Retention and cloud storage of the log: SBL-8.

**When the user says an answer is wrong:** Claude must tell a wrong
classification (fix the record; remembered as a rule, BL-10) from a wrong query
(fix the report or the meaning of a term). Give it evidence rather than relying
on a guess: an "explain this number" step (part of USE_CASES U6) shows the
accounts, filters and dates the query used and a total per account (rows only
with consent). Then Claude asks one question, e.g. "This counted only 'dining',
$120. Is a dinner missing, or should 'restaurants' count too?" A user pointing
at a transaction ("that's not groceries") usually means classification; at the
total or scope ("too low", "wrong month"), usually the query. Mark the wrong
answer so it's never reused or promoted.

**Not decided yet:** each tool's signature (what it takes and returns); whether
the Gemini parameterization pass stays or dates
are parameterized by rule; on the third repeat, whether Claude saves it (and
names it) or the server saves it itself.

# Done

Closed entries, kept for history.

## BL-9 — Old journal logic still uses the old accounts and rules

**Added:** 2026-10-26
**Related:** docs/BACKEND_IMPLEMENTATION_DECISIONS.md #2
**Status:** fixed 2026-12-02

**Problem:** Journal entries are now generated by rule from classified raw
transactions (`raw_transactions/generate_journal_entry.py`), against the
personal account list. Older code that reads or writes journal entries still
assumes the earlier accounts and conventions (e.g. spending as cash credits,
`counterparty` (was `recipient`) = "Self" on one side), so it will misread or
mis-write entries booked the new way:

- `prompts/report_definition_prompt.py` (`create_report_definition`), which
  writes SQL over `journal_lines`. (`prompts/financial_query_prompt.py` was
  rewritten for the new booking on 2026-11-03.)
- The LLM entry tools — `sync_journal_entries_from_transactions` and
  `_from_bank_statement` — with `GeneratedJournalLine`'s field descriptions and
  `prompts/extract_journal_entry_prompt.py`. `GeneratedJournalLine.counterparty`'s
  description still teaches "Self" on the expense side and the merchant on the
  other; booking puts the same counterparty on both lines. `db/journal_db.py`'s
  `update_journal` still replaces every entry because they save through it.

(Receipts moved to the new flow on 2026-11-09: `upload_receipt` makes a raw
transaction and books it; BACKEND_IMPLEMENTATION_DECISIONS.md #18.)

**Proposed fix:** rewire each onto the new accounts and rules, or retire it —
the Plaid tool is replaced by booking classified raw transactions; receipts and
statements could become raw transactions too.

**Fixed 2026-12-02:** the old tools were retired rather than rewired:
`sync_journal_entries_from_transactions`, `sync_journal_entries_from_bank_statement`,
`publish_journal` (replaced by `export_journal`), and link_bank's `create_account`,
`upload_statement`, `list_accounts`, `get_balance`, `get_transactions`,
`list_categories`, `update_categories`, `categorize_transaction`, with the code only
they used (old accounts, categories, statement parser, LLM entry extraction).
`update_journal` no longer replaces every entry. Still open: the report prompt
(BL-27).


## BL-4 — Re-linking a bank duplicates its raw transactions

**Added:** 2026-10-05
**Related:** BL-3
**Status:** merged into BL-5 (2026-11-22)

**Problem:** Raw transactions are kept when a Plaid item is unlinked (only
`plaid_item_id` is cleared), since a closed account can't be re-fetched and
Plaid only returns ~24 months. But `raw_transactions.id` is Plaid's
`transaction_id`, and a new link issues new ids for the same real purchases —
so the next sync saves them again alongside the old rows.

**Proposed fix (options):**
- Replace: on re-link, delete the account's old Plaid rows for the dates the
  new sync covers; keep older ones.
- Match: our own generated id plus a `plaid_transaction_id` column; match
  incoming transactions to existing rows by account + date + amount +
  description (by count) and update instead of inserting.

**Update 2026-11-11:** rows now have our own id and Plaid's in
`plaid_transaction_id` (BL-16). What's left is matching a re-link's new Plaid
ids to existing rows, part of BL-5.

## BL-15 — Receipts and Plaid transactions for the same purchase aren't matched

**Added:** 2026-11-10
**Related:** BACKEND_IMPLEMENTATION_DECISIONS.md #18; BL-4, BL-5
**Status:** fixed 2026-11-22 (PR #15)

**Problem:** A card receipt and the Plaid charge for the same purchase are both
booked, so the purchase counts twice. Example (made up): a receipt "Blue Bottle
Coffee Roasters", 2026-10-24, −12.50 on a card, and Plaid's "Blue Bottle
Coffee", 2026-10-25, −12.50 on the same card.

**Proposed fix:** match both ways — on receipt upload (against Plaid rows) and
on every Plaid sync (against receipts) — so arrival order doesn't matter. The
receipt wins (#18): the Plaid row is linked to it (e.g. a `receipt_id` column)
and not booked; if already booked, its entry is removed. v1 rules (no AI):
- same account;
- amount: exact; for dining, the charge may be up to 30% above the receipt (tip);
- date: Plaid date from 2 days before to 7 days after the receipt date;
- merchant: normalized names where one contains the other, or the first word
  matches (e.g. "blue bottle coffee roasters" / "blue bottle coffee");
- exactly one candidate, else leave unmatched and log it.

Uses the separate ids from BL-16.

- Also catch a receipt uploaded twice (raw transaction ids are random now, so
  re-uploading makes a second row).
- Open: pending → posted. Plaid removes the pending transaction and adds the
  posted one under a new id, so a receipt matched to the pending row would lose
  its link and the posted row would be booked again. Likely fix: when an added
  transaction's `pending_transaction_id` matches a stored row, update that row
  (new `plaid_transaction_id`, amount, date) and keep our id, classification
  and receipt link; the later "removed" then finds nothing. To check: whether
  every institution sets `pending_transaction_id`, and posted rows whose
  pending one we never saw.

**Priority:** right after the first round of receipt testing.

**Update 2026-11-12:** matching now means putting source transactions under one
transaction (BACKEND_IMPLEMENTATION_DECISIONS.md #19); the classifier already
sends all of a transaction's sources and reuses classifications per source.
When the posted Plaid version of a pending charge arrives, it should join the
pending one's transaction (Plaid's pending_transaction_id) or the receipt's,
rather than start a new one (TODO(BL-15) in classify_transactions.py).

**Fixed 2026-11-22** (feature/transaction-matching): receipts and bank
transactions are matched both ways (on upload and on sync) with the v1 rules
above, and merged into one transaction (BACKEND_IMPLEMENTATION_DECISIONS.md
#22); a pair the user rejected isn't merged again. Pending → posted updates the
pending row in place (#23). Not done: catching a receipt uploaded twice
(BL-19); asking before a match (BL-20).

## BL-16 — Raw transactions use Plaid's id as their own id (and its column is `id`)

**Added:** 2026-11-10
**Related:** BL-4, BL-5, BL-15, BL-17 (merged in)
**Status:** fixed 2026-11-11 (DB wiped and re-synced, no migration)

**Problem:** A Plaid row's `raw_transactions.id` is Plaid's `transaction_id`;
a receipt's is our own hash. So ids have two formats, and a re-link (new Plaid
ids for the same purchases) can't keep the same row.

**Proposed fix:** every raw transaction gets our own generated id; Plaid's id
moves to a `plaid_transaction_id` column (unique, null for other sources).
Plaid sync finds rows by `plaid_transaction_id` for added / modified / removed.
`journal_lines.raw_transaction_id` keeps pointing at our id. A re-link then
updates `plaid_transaction_id` on the matched row instead of adding a new one
(BL-4, BL-5). Existing data: `journal_lines.raw_transaction_id` (plain text,
no foreign key) still holds the old Plaid ids, so a migration must rewrite it
to the new ids along with `raw_transactions.id`; or wipe the DB and rebook,
since booking rebuilds every line from raw transactions.

Also rename `raw_transactions.id` → `raw_transaction_id` (and `RawTransaction.id`),
so the name matches `journal_lines.raw_transaction_id` (was BL-17).

**Fix (2026-11-11):** `raw_transaction_id` is ours (UniqueIdGenerator) for every
source; Plaid's id is in `plaid_transaction_id`, and Plaid sync finds rows by
it (`upsert_raw_transaction` keeps the stored id; `removed` deletes by Plaid
id). The server stops on a database from before this change and asks to wipe
it.

## BL-17 — Rename raw_transactions.id to raw_transaction_id

Merged into BL-16 (2026-11-11).

## BL-18 — Tables don't record when rows were created or last changed

**Added:** 2026-11-10
**Related:** BL-16, BL-17
**Status:** fixed 2026-11-11 (DB columns and models)

**Problem:** Only `journals`, `plaid_items` and `report_definitions` have
`created_at`, and no table has `updated_at`. `raw_transactions`,
`journal_lines`, `bank_accounts`, `journal_bank_accounts` and
`plaid_sync_cursors` have neither, so there's no way to tell when a
transaction arrived, was reclassified, or when an entry was booked.

**Proposed fix:** `created_at` and `updated_at` (UTC ISO 8601 text) on every
table. Set both on insert; on update, change only `updated_at` (upserts must
keep the original `created_at` on conflict). SQLite can't add a column with a
`CURRENT_TIMESTAMP` default to an existing table, so set them in code (or with
triggers). Existing rows: null, or do it in the same migration / DB wipe as
BL-16.
