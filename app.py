"""TicketResolve Slack deployment bot.

A `/deploy <environment>` slash command that triggers the TicketResolve
GitHub Actions CD pipeline (the same `terraform-apply.yml` workflow used in
Delivery 5 Deliverables C-F) via the GitHub REST `workflow_dispatch` API.

Runs in Slack Socket Mode, so it needs no public URL — ideal for a local demo.

Required environment variables (store them as secrets, never hardcode):
  SLACK_BOT_TOKEN   xoxb-...   Bot User OAuth token
  SLACK_APP_TOKEN   xapp-...   App-level token with connections:write (Socket Mode)
  GITHUB_TOKEN      ghp_...    PAT (or fine-grained token) with actions:write on the repo
  GITHUB_REPO       owner/repo (default: PabloP150/TicketResolve)
  WORKFLOW_FILE     workflow file name (default: terraform-apply.yml)
  DEPLOY_REF        git ref to run the workflow on (default: main)
"""

import os
import time
from datetime import datetime, timezone

import requests
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

# --- Configuration ----------------------------------------------------------
GITHUB_REPO = os.environ.get("GITHUB_REPO", "PabloP150/TicketResolve")
WORKFLOW_FILE = os.environ.get("WORKFLOW_FILE", "terraform-apply.yml")
DEPLOY_REF = os.environ.get("DEPLOY_REF", "main")
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]

# The only environments the bot will accept. Anything else is rejected.
VALID_ENVIRONMENTS = {"dev", "staging"}

GITHUB_API = "https://api.github.com"

app = App(token=os.environ["SLACK_BOT_TOKEN"])


def _gh_headers():
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _trigger_workflow(environment: str) -> None:
    """Call the GitHub workflow_dispatch API. Raises on non-204."""
    url = f"{GITHUB_API}/repos/{GITHUB_REPO}/actions/workflows/{WORKFLOW_FILE}/dispatches"
    resp = requests.post(
        url,
        headers=_gh_headers(),
        json={"ref": DEPLOY_REF, "inputs": {"environment": environment}},
        timeout=15,
    )
    if resp.status_code != 204:
        raise RuntimeError(
            f"GitHub workflow_dispatch failed: {resp.status_code} {resp.text}"
        )


def _find_run_url(since_epoch: float, attempts: int = 8, delay: float = 1.5) -> str:
    """Best-effort lookup of the run URL the dispatch just created.

    The dispatch API returns 204 with no body, so we poll the workflow's recent
    workflow_dispatch runs and return the newest one created at/after `since`.
    """
    url = f"{GITHUB_API}/repos/{GITHUB_REPO}/actions/workflows/{WORKFLOW_FILE}/runs"
    params = {"event": "workflow_dispatch", "per_page": 5}
    for _ in range(attempts):
        time.sleep(delay)
        resp = requests.get(url, headers=_gh_headers(), params=params, timeout=15)
        if resp.status_code == 200:
            for run in resp.json().get("workflow_runs", []):
                created = datetime.fromisoformat(
                    run["created_at"].replace("Z", "+00:00")
                ).timestamp()
                if created >= since_epoch - 5:
                    return run["html_url"]
    # Fall back to the Actions tab if the run is not visible yet.
    return f"https://github.com/{GITHUB_REPO}/actions/workflows/{WORKFLOW_FILE}"


@app.command("/deploy")
def handle_deploy(ack, respond, command):
    # Acknowledge within 3s (Slack requirement).
    ack()

    environment = (command.get("text") or "").strip().lower()

    if not environment:
        respond(
            response_type="ephemeral",
            text=":warning: Usage: `/deploy <environment>` where environment is one of: "
            + ", ".join(sorted(VALID_ENVIRONMENTS)),
        )
        return

    if environment not in VALID_ENVIRONMENTS:
        respond(
            response_type="ephemeral",
            text=f":x: Unknown environment `{environment}`. "
            f"Valid environments: {', '.join(sorted(VALID_ENVIRONMENTS))}.",
        )
        return

    triggered_at = datetime.now(timezone.utc)
    try:
        _trigger_workflow(environment)
    except Exception as err:  # noqa: BLE001 — surface any failure to the channel
        respond(
            response_type="ephemeral",
            text=f":x: Failed to trigger the deployment for `{environment}`: {err}",
        )
        return

    run_url = _find_run_url(triggered_at.timestamp())
    ts_human = triggered_at.strftime("%Y-%m-%d %H:%M:%S UTC")

    # Formatted (Block Kit) confirmation — environment, run URL and timestamp.
    respond(
        response_type="in_channel",
        blocks=[
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f":rocket: *TicketResolve deployment triggered*\n"
                        f"*Environment:* `{environment}`\n"
                        f"*Run:* <{run_url}|View in GitHub Actions>\n"
                        f"*Triggered at:* {ts_human}\n"
                        f"*By:* <@{command.get('user_id')}>"
                    ),
                },
            }
        ],
        text=f"Deployment triggered for {environment} — {run_url}",
    )


if __name__ == "__main__":
    handler = SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"])
    print(f"TicketResolve deploy bot started (repo={GITHUB_REPO}, workflow={WORKFLOW_FILE}).")
    handler.start()
