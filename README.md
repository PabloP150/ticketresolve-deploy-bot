# TicketResolve Slack Deployment Bot

A Slack bot that triggers the **TicketResolve** GitHub Actions CD pipeline with a
`/deploy <environment>` slash command. It calls the GitHub REST
`workflow_dispatch` API to start the same `terraform-apply.yml` workflow used in
Delivery 5 (Deliverables C–F) — not a separate one-off script — passing the
chosen environment as a workflow input.

> Infrastructure repository this bot deploys:
> **https://github.com/PabloP150/TicketResolve**
> (Delivery 5, Deliverable J. This bot intentionally lives in its own repo.)

## What it does

- Responds to `/deploy <environment>` in Slack.
- Accepts only the configured environments (`dev`, `staging`) and **rejects
  unrecognized names** with a clear error message.
- Triggers the GitHub Actions `terraform-apply.yml` workflow via
  `POST /repos/{owner}/{repo}/actions/workflows/{file}/dispatches` with
  `{"ref":"main","inputs":{"environment":"<env>"}}`.
- Replies in-channel with a formatted (Block Kit) message containing the
  **environment**, the **GitHub Actions run URL**, the **timestamp**, and who
  triggered it.
- Is safe to invoke repeatedly: the pipeline runs `terraform apply`, which is
  idempotent (exit code 0 on a no-op run). Triggering while a run is in progress
  is fine — the bot just starts another dispatch and replies without error.

## 1. Install & configure

```bash
git clone https://github.com/PabloP150/ticketresolve-deploy-bot.git
cd ticketresolve-deploy-bot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in the secrets below
```

### Create the Slack app

1. Create an app at https://api.slack.com/apps → *From scratch*.
2. **Socket Mode**: enable it and create an **App-Level Token** with the
   `connections:write` scope → this is `SLACK_APP_TOKEN` (`xapp-...`).
3. **Slash Commands**: create `/deploy` with a short description and usage hint
   `<environment>`.
4. **OAuth & Permissions**: add the bot scopes `commands` and `chat:write`,
   install the app to the workspace, and copy the **Bot User OAuth Token**
   (`xoxb-...`) → `SLACK_BOT_TOKEN`.

## 2. Required secrets / environment variables

Store these in the bot platform's secret mechanism (here: a local `.env` that is
git-ignored) — **never hardcode them in a committed file**.

| Variable | Purpose |
| --- | --- |
| `SLACK_BOT_TOKEN` | Bot User OAuth token (`xoxb-...`) |
| `SLACK_APP_TOKEN` | App-level token for Socket Mode (`xapp-...`, `connections:write`) |
| `GITHUB_TOKEN` | PAT / fine-grained token with **`actions: write`** on the infra repo |
| `GITHUB_REPO` | `owner/repo` (default `PabloP150/TicketResolve`) |
| `WORKFLOW_FILE` | Workflow file name (default `terraform-apply.yml`) |
| `DEPLOY_REF` | Git ref to run on (default `main`) |

## 3. Run

```bash
set -a; source .env; set +a
python app.py
```

The bot connects over Socket Mode (no public URL needed). In Slack:

```
/deploy dev        -> triggers a dev deployment, replies with the run URL
/deploy staging    -> triggers a staging deployment (reviewer-gated in GitHub)
/deploy prod       -> rejected: "Unknown environment `prod`"
/deploy            -> usage hint
```

## 4. Command syntax & supported environments

```
/deploy <environment>
```

Supported environments: **`dev`**, **`staging`** (these match the GitHub
Environments configured in the infrastructure repo). Any other value is rejected.

## Security notes

- The GitHub token and Slack tokens are read from the environment only; the
  repo's `.gitignore` excludes `.env`. A token committed to a public repo would
  be auto-revoked by GitHub.
- The token needs only `actions: write` (fine-grained, scoped to the single
  infra repo) — not full repo admin.
