"""Where the backend keeps its secrets and local data: outside this package
folder, so tools that scan it (black, mypy, pytest) never touch them."""

import os
from pathlib import Path

SECRETS_DIR = Path(__file__).parent.parent / "balanceai_backend_secrets"

# Receipt images for upload_receipt. Inside the secrets folder by default, which
# Claude Code is denied, so the assistant can't open them; upload_receipt reads
# only from here. BALANCEAI_RECEIPTS_DIR points elsewhere, e.g. for tests.
RECEIPTS_DIR = Path(os.environ.get("BALANCEAI_RECEIPTS_DIR") or SECRETS_DIR / "receipts")

# CSV exports (export_journal). Inside the secrets folder by default, which
# Claude Code is denied, so exported rows never reach the assistant.
# BALANCEAI_EXPORTS_DIR points elsewhere, e.g. for tests.
EXPORTS_DIR = Path(os.environ.get("BALANCEAI_EXPORTS_DIR") or SECRETS_DIR / "exports")

# Server logs: the repo's logs/ folder by default, wherever it's cloned (Claude
# Code is denied it). BALANCEAI_LOGS_DIR points elsewhere.
LOGS_DIR = Path(
    os.environ.get("BALANCEAI_LOGS_DIR") or Path(__file__).resolve().parents[2] / "logs"
)
