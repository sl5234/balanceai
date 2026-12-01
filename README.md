<p align="center">
  <img src="docs/assets/logo.svg" width="96" alt="BalanceAI logo">
</p>

# balanceai

Automated accounting tool for receipt handling and basic bookkeeping.

## Demo

Link a bank (Plaid Sandbox), sync, ask about spending, and upload a receipt that
merges with its bank charge.

https://github.com/user-attachments/assets/8079a677-dd2d-449f-8ea0-c19ed82ca222


https://github.com/user-attachments/assets/1754dd0f-b755-4de2-a45b-848a146fb04c


Backend setup, MCP tool reference, and supported banks: see
[`src/balanceai_backend/README.md`](src/balanceai_backend/README.md).

## Setup

### Secret scanning (whole repo)

A [gitleaks](https://github.com/gitleaks/gitleaks) pre-commit hook
(`.pre-commit-config.yaml`) blocks commits that contain credentials (API keys,
tokens, passwords). It doesn't catch real transaction data; see the pre-commit
checklist in `src/balanceai_backend/DEVELOPMENT.md`. One-time setup, from the
repo root:

```bash
brew install gitleaks pre-commit
gitleaks git --redact -v      # scan the existing git history once (secrets masked)
pre-commit install            # install the hook into .git/hooks
pre-commit run --all-files    # check all tracked files now
```

### Frontend

The Expo project lives in `src/balanceai_frontend/` (its own `package.json`) — run commands from there:

```bash
cd src/balanceai_frontend
npm install            # first time / after pulling dependency changes
npx expo start          # start dev server (then press i, a, or w)
npx expo start --ios
npx expo start --android
npx expo start --web
```
