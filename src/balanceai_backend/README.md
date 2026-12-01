# balanceai_backend

## Setup

### Claude Code

```bash
cd src/balanceai_backend
claude mcp add balanceai_bookkeeping -- venv/bin/python -m balanceai_backend.servers.bookkeeping_server
claude mcp add balanceai_link_bank -- venv/bin/python -m balanceai_backend.servers.link_bank_server
```

Or add directly to `~/.claude.json`:

```json
{
  "mcpServers": {
    "balanceai_bookkeeping": {
      "command": "/Users/sl5234/Workspace/BalanceAI/src/balanceai_backend/venv/bin/python",
      "args": ["-m", "balanceai_backend.servers.bookkeeping_server"]
    },
    "balanceai_link_bank": {
      "command": "/Users/sl5234/Workspace/BalanceAI/src/balanceai_backend/venv/bin/python",
      "args": ["-m", "balanceai_backend.servers.link_bank_server"]
    }
  }
}
```

Then restart Claude Code.

See `DEVELOPMENT.md` for setup, linting, formatting, and testing commands.

## Available Tools

### balanceai_bookkeeping (Journals)

| Tool | Description |
|------|-------------|
| `create_journal` | Create a new journal for a bank account |
| `update_journal` | Update journal properties |
| `list_journals` | List all journals |
| `upload_receipt` | Read a receipt from the receipts folder and book it, after you confirm |

### balanceai_link_bank (Bank Accounts)

| Tool | Description |
|------|-------------|
| `create_account` | Create a new bank account |
| `upload_statement` | Parse a bank statement PDF and store transactions |
| `list_accounts` | List all linked bank accounts |
| `get_balance` | Get account balances |
| `get_transactions` | Query transactions with filters |
| `list_categories` | List categories for an account |
| `update_categories` | Replace category list for an account |
| `categorize_transaction` | Manually or AI-categorize a transaction |
| `link_bank` | Connect a new bank via Plaid Hosted Link (opens a browser, blocks up to 5 min) |
| `list_linked_banks` | List banks linked via Plaid |
| `sync_bank_transactions` | Pull the latest transactions for a linked bank via Plaid |
| `get_bank_transactions` | Query transactions synced from Plaid |

`link_bank` can also be run as a one-time local CLI command instead:
`venv/bin/python -m balanceai_backend.bank_link.link`

## Receipts

Always put receipt images in the receipts folder, then ask the assistant to
upload one by its file name (e.g. "upload blue_bottle.jpg"):

```
src/balanceai_backend_secrets/receipts/
```

(or the folder `BALANCEAI_RECEIPTS_DIR` points to). `upload_receipt` reads only
from this folder, so it can't be pointed at other files on your machine. The
folder is inside the secrets folder, which Claude Code is denied, so the
assistant can't open the images; their contents are shown only to you, in the
confirmation prompt. Supported: .jpg, .png, .gif, .webp.

### Saving receipts from your phone (Google Drive)

Optional: make the receipts folder a Google Drive folder, so a photo saved on
your phone (Android or iPhone) shows up on your Mac. Note that the images then
also live in Google Drive, not only on your Mac.

One-time setup:

1. **Phone:** in the Google Drive app, create a folder `BalanceAI Receipts`.
2. **Mac:** install [Google Drive for desktop](https://www.google.com/drive/download/)
   and sign in with the same account. In Finder, open Google Drive → My Drive,
   right-click `BalanceAI Receipts` → **Available offline** (so the files are on
   disk, not only in the cloud). Then right-click it, hold Option, and choose
   **Copy "BalanceAI Receipts" as Pathname**.
3. **Point the bookkeeping server at it.** Re-add the server with
   `BALANCEAI_RECEIPTS_DIR` set to that path. `-s user` saves it for every
   terminal and Claude session, so this runs once. Keep any other `-e` variables
   your server already has (`claude mcp get <name>` shows them).

   ```bash
   claude mcp remove balanceai_bookkeeping -s user
   claude mcp add balanceai_bookkeeping -s user \
     -e BALANCEAI_RECEIPTS_DIR="<path from step 2>" \
     -- <repo>/src/balanceai_backend/venv/bin/python -m balanceai_backend.servers.bookkeeping_server
   ```

4. **Keep the assistant out of the folder:** it's no longer inside the secrets
   folder, so add a deny rule to `~/.claude/settings.json`:

   ```json
   "permissions": {
     "deny": ["Read(~/Library/CloudStorage/GoogleDrive-*/My Drive/BalanceAI Receipts/**)"]
   }
   ```

5. Restart Claude Code.

Each receipt: on your phone, take a photo → Share → Drive → `BalanceAI Receipts`.
Back at your Mac, ask the assistant to upload it by its file name.

## Supported Banks

- Chase
