import base64
import json
import os
import sys
import urllib.error
import urllib.request

JIRA_SUMMARY_MAX_LEN = 255
JIRA_DESCRIPTION_MAX_LEN = 30000
JIRA_CREATED_LABEL = "jira-created"


def require_env(name: str) -> str:
    """Return a non-empty environment variable or exit with a clear error."""
    value = os.environ.get(name, "").strip()
    if not value:
        print(f"Missing or empty required environment variable: {name}", file=sys.stderr)
        sys.exit(1)
    return value


def http_post_json(url: str, payload: dict, headers: dict, timeout: int = 15) -> dict:
    """Send a JSON POST request using Python's standard library."""
    data = json.dumps(payload).encode("utf-8")
    req_headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        **headers,
    }
    request = urllib.request.Request(url, data=data, headers=req_headers, method="POST")

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        print(f"HTTP {exc.code} error calling {url}: {error_body}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as exc:
        print(f"Network error calling {url}: {exc.reason}", file=sys.stderr)
        sys.exit(1)


def sanitize_summary(title: str) -> str:
    """Remove newlines and enforce Jira's 255-character summary limit."""
    cleaned = " ".join(title.splitlines()).strip()
    if len(cleaned) <= JIRA_SUMMARY_MAX_LEN:
        return cleaned
    return cleaned[: JIRA_SUMMARY_MAX_LEN - 3] + "..."


def truncate_description(text: str) -> str:
    """Keep description safely under Jira Cloud's 32,767-character limit."""
    if len(text) <= JIRA_DESCRIPTION_MAX_LEN:
        return text
    return text[: JIRA_DESCRIPTION_MAX_LEN - 20] + "\n\n... (truncated)"


def post_github_comment(repo: str, issue_number: str, token: str, body: str) -> None:
    """Post a comment on the GitHub issue with the created Jira link."""
    url = f"https://api.github.com/repos/{repo}/issues/{issue_number}/comments"
    headers = {
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    http_post_json(url, {"body": body}, headers)


def add_github_label(repo: str, issue_number: str, token: str, label: str) -> None:
    """Add a label to the GitHub issue to prevent duplicate Jira tickets."""
    url = f"https://api.github.com/repos/{repo}/issues/{issue_number}/labels"
    headers = {
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    http_post_json(url, {"labels": [label]}, headers)


def create_jira_issue() -> None:
    # 1. Validate required Jira & GitHub environment variables
    base_url = require_env("JIRA_BASE_URL").rstrip("/")
    email = require_env("JIRA_EMAIL")
    api_token = require_env("JIRA_API_TOKEN")
    project_key = require_env("JIRA_PROJECT_KEY")
    issue_type = os.environ.get("JIRA_ISSUE_TYPE", "Task").strip() or "Task"

    github_token = require_env("GITHUB_TOKEN")
    github_repo = require_env("GITHUB_REPOSITORY")
    issue_number = require_env("ISSUE_NUMBER")
    issue_title = require_env("ISSUE_TITLE")
    issue_body = os.environ.get("ISSUE_BODY", "").strip() or "No description provided."
    issue_url = require_env("ISSUE_URL")

    # 2. Build the Jira REST API v3 payload (with ADF description and length limits)
    summary = sanitize_summary(issue_title)
    description_text = truncate_description(f"Created from GitHub: {issue_url}\n\n{issue_body}")

    payload = {
        "fields": {
            "project": {"key": project_key},
            "issuetype": {"name": issue_type},
            "summary": summary,
            "description": {
                "type": "doc",
                "version": 1,
                "content": [
                    {
                        "type": "paragraph",
                        "content": [{"type": "text", "text": description_text}],
                    }
                ],
            },
        }
    }

    # 3. Create the Jira issue using HTTP Basic Auth
    auth_token = base64.b64encode(f"{email}:{api_token}".encode("utf-8")).decode("ascii")
    jira_url = f"{base_url}/rest/api/3/issue"
    created = http_post_json(
        jira_url,
        payload,
        headers={"Authorization": f"Basic {auth_token}"},
    )

    jira_key = created["key"]
    jira_browse_url = f"{base_url}/browse/{jira_key}"
    print(f"Created Jira issue: {jira_key} ({jira_browse_url})")

    # 4. Comment back on the GitHub issue and label it to prevent duplicates
    post_github_comment(
        github_repo,
        issue_number,
        github_token,
        f"Created Jira issue: [{jira_key}]({jira_browse_url})",
    )
    add_github_label(github_repo, issue_number, github_token, JIRA_CREATED_LABEL)


if __name__ == "__main__":
    create_jira_issue()
