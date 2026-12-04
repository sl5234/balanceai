# balanceai_backend

## Setup

Install it first (see `DEVELOPMENT.md`: venv and `pip install -e ".[dev]"`).

### Keys

Everything comes from one file, `src/balanceai_backend_secrets/.env` (git-ignored,
and denied to Claude Code). No cloud account is needed beyond these keys.

```bash
cd src/balanceai_backend
cp .env.example ../balanceai_backend_secrets/.env
chmod 600 ../balanceai_backend_secrets/.env
```

Then fill it in:

- Plaid: `PLAID_CLIENT_ID`, `PLAID_SECRET`, `PLAID_ENV` (from
  https://dashboard.plaid.com, Team Settings > Keys; start with `sandbox`).
- AI providers: `ANTHROPIC_API_KEY` (classification, receipts, questions),
  `GEMINI_API_KEY` (report definitions), `TAVILY_API_KEY` (merchant lookup).

A missing key is reported by name when a tool first needs it.

### Claude Code

```bash
cd src/balanceai_backend
claude mcp add balanceai_bookkeeping -s user -- "$PWD/venv/bin/python" -m balanceai_backend.servers.bookkeeping_server
claude mcp add balanceai_link_bank -s user -- "$PWD/venv/bin/python" -m balanceai_backend.servers.link_bank_server
```

Or add directly to `~/.claude.json`:

```json
{
  "mcpServers": {
    "balanceai_bookkeeping": {
      "command": "<repo>/src/balanceai_backend/venv/bin/python",
      "args": ["-m", "balanceai_backend.servers.bookkeeping_server"]
    },
    "balanceai_link_bank": {
      "command": "<repo>/src/balanceai_backend/venv/bin/python",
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
| `create_journal` | Create a journal (set of books) and choose its bank accounts |
| `update_journal` | Rename a journal or change its bank accounts |
| `delete_journal` | Delete a journal and its entries |
| `list_journals` | List all journals |
| `export_journal` | Write a journal's lines to a CSV in the exports folder |
| `upload_receipt` | Read a receipt from the receipts folder and book it, after you confirm |
| `list_journal_entries` | List a journal's entries, after you approve sharing them |
| `analyze_financial_question` | Answer a spending or income question from the journal |
| `create_report_definition`, `list_report_definitions`, `delete_report_definition`, `generate_report` | Saved reports: read-only over your journals; `generate_report(export_csv=True)` writes a CSV to the exports folder (being redesigned: docs/BACKLOGS.md BL-27) |

### balanceai_link_bank (Bank Accounts)

| Tool | Description |
|------|-------------|
| `link_bank` | Connect a bank via Plaid Hosted Link (opens a browser, waits up to 5 min) |
| `update_bank_link` | Log in again, or add or remove accounts, on a linked bank |
| `list_linked_banks` | List banks linked via Plaid |
| `list_bank_accounts` | List bank accounts |
| `sync_bank_transactions` | Pull the latest transactions for a linked bank and book them |
| `get_bank_transactions` | Query synced transactions, after you approve sharing them |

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

Any bank Plaid supports. Statement PDFs aren't supported (docs/BACKLOGS.md
BL-23).
