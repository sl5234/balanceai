#!/usr/bin/env bash
# BalanceAI setup: install, add your keys, connect to Claude Code.
# Safe to run again: it never overwrites a key you don't re-enter.
#
#   git clone https://github.com/sl5234/balanceai.git && cd balanceai && ./setup.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/src/balanceai_backend"
SECRETS="$ROOT/src/balanceai_backend_secrets"
ENV_FILE="$SECRETS/.env"
VENV_PY="$BACKEND/venv/bin/python"

# Run from a normal terminal, the script can ask for your keys. Run from inside
# a Claude Code session (by Claude, or with "!"), there's no keyboard to type
# into and Claude Code guards its own settings, so it says what to do instead.
INTERACTIVE=0
[ -t 0 ] && INTERACTIVE=1
IN_CLAUDE="${CLAUDECODE:-}"
DENY_RULE="Read(/$SECRETS/**)"  # "//" means an absolute path in Claude Code rules

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

# --- 1. Prerequisites -------------------------------------------------------
say "1/5 Checking what you need"
[ "$(uname)" = "Darwin" ] || echo "Note: BalanceAI is only tested on macOS so far."
PY=""
for candidate in python3.13 python3.12 python3; do
  if command -v "$candidate" >/dev/null 2>&1 &&
    "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
    PY="$candidate"
    break
  fi
done
[ -n "$PY" ] || fail "Python 3.12 or newer is needed: https://www.python.org/downloads/ (or: brew install python@3.13)"
command -v claude >/dev/null 2>&1 || fail "Claude Code is needed: https://claude.com/claude-code"
echo "Found $("$PY" --version) and Claude Code."

# --- 2. Install -------------------------------------------------------------
say "2/5 Installing (a few minutes the first time)"
# pip's own output is kept in a log and shown only if something fails.
INSTALL_LOG="${TMPDIR:-/tmp}/balanceai-install.log"
if [ -x "$VENV_PY" ] || "$PY" -m venv "$BACKEND/venv" >"$INSTALL_LOG" 2>&1; then
  if "$VENV_PY" -m pip install --quiet --upgrade pip >>"$INSTALL_LOG" 2>&1 &&
    "$VENV_PY" -m pip install --quiet -e "$BACKEND[dev]" >>"$INSTALL_LOG" 2>&1; then
    rm -f "$INSTALL_LOG"
    echo "Installed."
  else
    tail -n 20 "$INSTALL_LOG"
    fail "Install failed (the last lines are above; the full log is $INSTALL_LOG). Check your internet connection and run ./setup.sh again."
  fi
else
  cat "$INSTALL_LOG"
  fail "Couldn't create the Python environment (details above). Run ./setup.sh again once that's fixed."
fi

# --- 3. Keys ----------------------------------------------------------------
say "3/5 Your keys"
mkdir -p "$SECRETS"
chmod 700 "$SECRETS"
[ -f "$ENV_FILE" ] || cp "$BACKEND/.env.example" "$ENV_FILE"
chmod 600 "$ENV_FILE"
echo "Keys are saved in $ENV_FILE (only you can read it)."
echo "Not sure how to get one? Ask your AI assistant, e.g. \"How do I get a Plaid Sandbox API key?\""

# set_key NAME "prompt" hidden|visible: asks for a value and writes NAME=value
# into .env. The value goes to Python through the environment, not the command
# line, so it never shows up in the process list.
set_key() {
  local name="$1" prompt="$2" value
  if [ "$3" = "hidden" ]; then
    read -r -s -p "$prompt: " value
    echo
  else
    read -r -p "$prompt: " value
  fi
  [ -z "$value" ] && return 0
  KEY_NAME="$name" KEY_VALUE="$value" "$VENV_PY" - "$ENV_FILE" <<'PY'
import os, re, sys

path, name, value = sys.argv[1], os.environ["KEY_NAME"], os.environ["KEY_VALUE"]
lines = open(path).read().splitlines()
for i, line in enumerate(lines):
    if re.match(rf"\s*{re.escape(name)}\s*=", line):
        lines[i] = f"{name}={value}"
        break
else:
    lines.append(f"{name}={value}")
with open(path, "w") as f:
    f.write("\n".join(lines) + "\n")
PY
}

if [ "$INTERACTIVE" = 1 ]; then
  echo "Press Enter to skip a key (or keep the one already there)."
  set_key PLAID_CLIENT_ID "Plaid client ID (dashboard.plaid.com > Team Settings > Keys)" visible
  set_key PLAID_SECRET "Plaid Sandbox secret" hidden
  set_key ANTHROPIC_API_KEY "Anthropic API key (console.anthropic.com)" hidden
  set_key GEMINI_API_KEY "Gemini API key, optional: for saved reports (aistudio.google.com/apikey)" hidden
  set_key TAVILY_API_KEY "Tavily API key, optional: merchant lookups (app.tavily.com)" hidden
else
  echo "No keyboard here, so the keys weren't asked for. Open that file and fill in:"
  echo "  PLAID_CLIENT_ID, PLAID_SECRET (Sandbox), ANTHROPIC_API_KEY; optional: GEMINI_API_KEY, TAVILY_API_KEY"
fi

# --- 4. Claude Code ---------------------------------------------------------
say "4/5 Connecting to Claude Code"
for server in bookkeeping link_bank; do
  name="balanceai_$server"
  claude mcp remove "$name" -s user >/dev/null 2>&1 || true
  claude mcp add "$name" -s user -- "$VENV_PY" -m "balanceai_backend.servers.${server}_server" >/dev/null
  echo "Added $name."
done

# --- 5. Keep Claude out of your data ----------------------------------------
say "5/5 Keeping Claude out of your data"
echo "Your bank data, keys, receipts and exports are kept in:"
echo "  $SECRETS"
if [ "$INTERACTIVE" = 1 ] && [ -z "$IN_CLAUDE" ]; then
  read -r -p "Add a rule so Claude Code can't open that folder directly? [Y/n] " answer
else
  answer="skip"
fi
if [ "$answer" = "skip" ]; then
  echo "Add this rule yourself, in ~/.claude/settings.json under \"permissions\": {\"deny\": [...]}:"
  echo "  \"$DENY_RULE\""
elif [[ ! "${answer:-}" =~ ^[Nn] ]]; then
  DENY_RULE="$DENY_RULE" "$VENV_PY" - <<'PY'
import json, os, shutil, sys
from pathlib import Path

settings = Path.home() / ".claude" / "settings.json"
rule = os.environ["DENY_RULE"]
data = {}
if settings.exists():
    try:
        data = json.loads(settings.read_text() or "{}")
    except json.JSONDecodeError:
        sys.exit(f"{settings} isn't valid JSON, so it wasn't changed. Add this to permissions.deny yourself: {rule}")
    shutil.copy(settings, settings.with_name("settings.json.bak"))
deny = data.setdefault("permissions", {}).setdefault("deny", [])
if rule in deny:
    print("The rule is already there.")
else:
    deny.append(rule)
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Added to {settings} (the old one is saved as settings.json.bak).")
PY
fi

say "Done."
if [ -n "$IN_CLAUDE" ]; then
  echo "Claude Code loads new tools when it starts: type /exit, then run claude again."
  echo "Then say:"
else
  echo "Start Claude Code (if it's already open, restart it: /exit, then claude) and say:"
fi
echo "  Link my bank      (in Plaid, pick any bank and log in with user_good / pass_good)"
echo "  Sync my transactions"
echo "  How much did I spend this month?"
echo
echo "Receipts: put a photo in $SECRETS/receipts/ and say \"upload my receipt <file name>\"."
