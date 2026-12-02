"""
BalanceAI Link Bank MCP Server

Provides tools for managing bank accounts, transactions, and categories —
whether sourced from uploaded statement PDFs or synced from Plaid.
"""

import logging
from pathlib import Path

import plaid
from mcp.server.fastmcp import Context, FastMCP

from balanceai_backend.bank_link.link import run_plaid_link_flow
from balanceai_backend.bank_link.linked_banks import (
    find_linked_bank,
    handle_already_linked_bank,
    resolve_duplicate_link,
    update_link,
)
from balanceai_backend.bank_link.plaid_item_db import find_plaid_items as db_find_plaid_items
from balanceai_backend.config import settings
from balanceai_backend.dagger.aws import AWSClients
from balanceai_backend.db.bank_account_db import find_bank_accounts as db_find_bank_accounts
from balanceai_backend.helpers.plaid_helper import save_linked_plaid_item
from balanceai_backend.models.consent import ShareTransactionsConsent
from balanceai_backend.services.plaid import plaid_error_code
from balanceai_backend.source_transactions.process_source_transactions import (
    classify_and_book_transactions,
)
from balanceai_backend.source_transactions.source_transaction_db import (
    find_source_transactions as db_find_source_transactions,
)
from balanceai_backend.source_transactions.sync_source_transactions_from_plaid import (
    sync_source_transactions_from_plaid,
)

logger = logging.getLogger(__name__)


def _log_to_file() -> None:
    """Log every balanceai_backend module the server uses (not just this file)
    to a file next to the bookkeeping server's, so sync and classification
    problems can be read afterwards. Called on startup only, so tests that
    import this module don't write to the real log."""
    log_path = Path(__file__).resolve().parents[3] / "logs" / "link_bank_server.log"
    log_path.parent.mkdir(exist_ok=True)
    package_logger = logging.getLogger("balanceai_backend")
    package_logger.setLevel(logging.INFO)
    handler = logging.FileHandler(log_path, mode="a")
    handler.setFormatter(logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s"))
    package_logger.addHandler(handler)


# TODO: the "after sync_bank_transactions" guideline below is a stopgap for a skill
# that runs link bank -> sync transactions -> journal -> journal entries end to
# end (docs/BACKLOGS.md BL-6). Extend it to ask which accounts to include.
mcp = FastMCP(
    "balanceai_link_bank",
    instructions="""
    BalanceAI Link Bank is an MCP server for managing bank accounts and transactions
    from banks linked via Plaid.

    General behavioral guidelines for the MCP client:
    - Monetary amounts are in USD unless otherwise noted.
    - link_bank opens a browser window and waits up to 5 minutes while the user
      logs into their bank on Plaid's hosted page — tell the user to check their
      browser after calling it, and that if they close the page without
      finishing, they press Esc to stop waiting (the same for update_bank_link).
      The Plaid access token is never returned by any tool.
    - Never link a bank that's already linked: pass the bank's name to link_bank,
      which checks. To get new transactions use sync_bank_transactions; to log in
      again or add/remove accounts use update_bank_link.
    - get_bank_transactions asks the user to approve sharing transaction data before
      returning it. If the user declines, do not retry unless they ask you to.
    - After sync_bank_transactions, check whether the synced bank's accounts are in a
      journal (set of books): call the bookkeeping server's list_journals and look at
      each journal's bank_account_ids. For accounts in no journal, ask the user which
      journal they belong in, or whether to leave any out. Offer the existing
      journals, or creating a new one — suggest the name "Personal" if there are
      none. Create a journal (create_journal) only once the user has confirmed its
      name, and add accounts with create_journal or update_journal's
      bank_account_ids — update_journal replaces the whole list, so include the
      accounts already there. Transactions in a journal's accounts are booked
      automatically, on every sync and when accounts are added with create_journal
      or update_journal.
    """,
)

_aws_clients = AWSClients(region_name=settings.aws_region)
if not _aws_clients.is_initialized():
    _aws_clients.initialize()
settings.set_aws_clients(_aws_clients)


@mcp.tool()
async def link_bank(bank_name: str | None = None) -> dict:
    """
    Connect a bank via Plaid Hosted Link.

    Pass bank_name whenever the user names the bank (e.g. "Acme Bank"). If that
    bank is already linked, it isn't linked again:
    - its login needs fixing: opens Plaid to log in again on the same
      connection (as update_bank_link); the result has "updated": True.
    - otherwise nothing opens; the result has "already_linked": True. With no
      error_code, ask the user what they want: sync new transactions
      (sync_bank_transactions), add or remove accounts (update_bank_link with
      add_accounts=True), or log in again (update_bank_link). With an
      error_code, the bank has a problem logging in again won't fix (e.g. it's
      down): tell the user to try again later.
    To connect a different login at a bank that's already linked (e.g. a
    joint account under someone else's login), call it without bank_name.

    Opens a Plaid-hosted webpage in the browser where the user logs into their
    bank — the MCP client should tell the user to check their browser and log
    in. Waits up to 5 minutes for them to finish; cancelling the tool call
    stops waiting. Closing the Plaid page doesn't end the wait (only Plaid's
    own X does): tell the user that if they close it, they press Esc to cancel,
    then link again. The resulting access token is written straight to local
    storage and never returned here.

    Args:
        bank_name: The bank the user named, if any.

    Returns:
        dict with item_id, institution_name, and bank_accounts: {"saved": [bank
        account ids], "skipped": [{"plaid_account_id", "display_name", "reason"}]} —
        accounts that couldn't be added (unsupported type, no last 4 digits, or an
        id clash) are listed under skipped. Plus "updated": True if an already
        linked bank's login was fixed. Or, if nothing was opened:
        {"already_linked": True, "item_id", "institution_name", "error_code"}.
        Or, if the new link duplicated a bank that's already linked, it isn't
        kept: {"duplicate_removed": True, "item_id", "institution_name",
        "message"}. Pass the message on; with "login_required": True, offer
        to log in again with update_bank_link.

    Raises:
        LinkExitedError: if the user exits Hosted Link, or Plaid reports an error.
        TimeoutError: if the user doesn't complete the connection within 5 minutes.
    """
    # TODO: plaid.ApiException from here reaches the user as is; raise a plain,
    # non-technical error instead (see sync_bank_transactions).
    linked = find_linked_bank(bank_name) if bank_name else None
    if linked is not None:
        response = await handle_already_linked_bank(linked)
        if response is not None:
            return response

    item = await run_plaid_link_flow()
    duplicate = resolve_duplicate_link(item)
    if duplicate is not None:
        return duplicate
    bank_accounts = save_linked_plaid_item(item)
    return {
        "item_id": item.item_id,
        "institution_name": item.institution_name,
        "bank_accounts": bank_accounts,
    }


@mcp.tool()
async def update_bank_link(item_id: str, add_accounts: bool = False) -> dict:
    """
    Fix or change a bank that's already linked, instead of linking it again
    (a new link would create a second connection for the same accounts).
    Opens a Plaid page in the browser like link_bank; tell the user to check
    their browser. Waits up to 5 minutes; cancelling the tool call stops waiting.

    Use it when:
    - A sync says the bank needs the user to log in again (expired login,
      changed password, or access revoked at the bank): add_accounts=False.
      This also renews the bank's consent when it's close to expiring.
    - The user wants to add accounts (e.g. one opened since, or one not
      picked when linking) or stop syncing some: add_accounts=True, to show
      the account picker. Some banks show the picker either way.

    The connection stays the same, so syncing continues where it left off,
    with nothing synced twice. Afterwards, ask the user whether to sync now
    (sync_bank_transactions); added accounts' transactions come in then.

    Args:
        item_id: The linked bank (see list_linked_banks).
        add_accounts: Show the account picker.

    Returns:
        dict with item_id, institution_name, and bank_accounts {"saved",
        "skipped"}: the accounts after the update.

    Raises:
        ValueError: if no bank with that item_id is linked.
        LinkExitedError: if the user exits, or Plaid reports an error.
        TimeoutError: if the user doesn't finish within 5 minutes.
    """
    items = db_find_plaid_items(item_id=item_id)
    if not items:
        raise ValueError("That bank isn't linked. See list_linked_banks.")
    # TODO: plain error for plaid.ApiException (see sync_bank_transactions).
    return await update_link(items[0], add_accounts=add_accounts)


@mcp.tool()
def list_linked_banks() -> list[dict]:
    """
    List banks linked via Plaid.

    Returns:
        List of linked items with item_id, institution_id, and institution_name.
        Never includes the Plaid access_token — that stays server-side.
    """
    items = db_find_plaid_items()
    return [
        {
            "item_id": item.item_id,
            "institution_id": item.institution_id,
            "institution_name": item.institution_name,
        }
        for item in items
    ]


@mcp.tool()
def list_bank_accounts(item_id: str | None = None) -> list[dict]:
    """
    List bank accounts — currently those created from banks linked via Plaid.

    Args:
        item_id: Optional Plaid item to filter by (see list_linked_banks).

    Returns:
        List of bank accounts with id, institution_name, account_type, last4,
        display_name, plaid_institution_id, plaid_item_id, and plaid_account_id.
    """
    return [a.to_dict() for a in db_find_bank_accounts(plaid_item_id=item_id)]


@mcp.tool()
def sync_bank_transactions(item_id: str | None = None) -> dict:
    """
    Pull the latest transaction changes for a linked bank via Plaid's /transactions/sync,
    classify that bank's transactions that aren't classified yet, then book every
    journal holding one of its accounts.
    The access token never leaves the server — pass the item_id from list_linked_banks.

    Args:
        item_id: The Plaid item to sync. Optional if exactly one bank is linked, in
            which case that item is used automatically. Required once more than one
            bank is linked — look it up via list_linked_banks.

    Returns:
        dict with transaction counts {"added", "modified", "removed"} plus
        "bank_accounts": {"saved", "skipped"} — the bank accounts created/updated
        from the item first — "matched" (receipts merged with their bank
        transaction), "classification": {"classified",
        "unclassified", "errors"}, and "booking": {journal_id: {"booked",
        "transfers_paired"} or {"error"}}. Classification and booking problems are
        reported there rather than raised; the pulled transactions are saved
        either way.

    Raises:
        ValueError: if a transaction belongs to a Plaid account that has no bank
            account (it was skipped at link/sync time).
    """
    if item_id is None:
        items = db_find_plaid_items()
        if not items:
            raise ValueError("No banks are linked yet.")
        if len(items) > 1:
            raise ValueError("Multiple banks are linked — specify item_id (see list_linked_banks).")
        item_id = items[0].item_id
    try:
        result = sync_source_transactions_from_plaid(item_id)
    except plaid.ApiException as e:
        if plaid_error_code(e) == "ITEM_LOGIN_REQUIRED":
            raise ValueError("Your bank needs you to log in again before it can sync.") from e
        # TODO: raise a plain, non-technical error instead of Plaid's (log only its
        # error_code). Same for link_bank and update_bank_link.
        raise
    # TODO: classifying and booking here makes a first sync with a lot of history one long
    # tool call. Move it to event-driven syncing or a workflow engine.
    # See docs/BACKLOGS.md BL-7.
    result.update(classify_and_book_transactions(item_id))
    return result


@mcp.tool()
async def get_bank_transactions(
    ctx: Context,
    item_id: str | None = None,
    account_id: str | None = None,
) -> list[dict]:
    """
    Query Plaid transactions already pulled down by sync_bank_transactions.

    Transactions are private, so the user is asked to approve sharing them before any
    are returned.

    Args:
        item_id: Filter to a specific linked bank
        account_id: Filter to a specific bank account (BankAccount id)

    Returns:
        List of transactions with id, account_id, date, description, amount, and category

    Raises:
        PermissionError: if the user declines or cancels the approval prompt.
    """
    transactions = db_find_source_transactions(
        plaid_item_id=item_id, account_id=account_id, source="plaid"
    )
    if not transactions:
        return []

    dates = [d for t in transactions if (d := t.posting_date or t.transaction_date)]
    result = await ctx.elicit(
        message=(
            f"Share {len(transactions)} bank transactions "
            f"({min(dates).isoformat()} to {max(dates).isoformat()}) with the assistant?"
        ),
        schema=ShareTransactionsConsent,
    )
    if result.action != "accept":
        raise PermissionError("User declined to share bank transactions.")
    return [t.to_dict() for t in transactions]


if __name__ == "__main__":
    _log_to_file()
    mcp.run()
