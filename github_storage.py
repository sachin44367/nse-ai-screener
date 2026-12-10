import json
import base64
from datetime import datetime, timezone
import requests

class GitHubStorage:
    def __init__(self, token: str, repo_owner: str = "sachin44367", repo_name: str = "nse-ai-screener", branch: str = "main"):
        self.token = token
        self.repo_owner = repo_owner
        self.repo_name = repo_name
        self.branch = branch
        self.base_url = f"https://github.com{repo_owner}/{repo_name}/contents"
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _upsert_json_file(self, file_path: str, payload: dict | list, commit_message: str) -> dict:
        url = f"{self.base_url}/{file_path}"

        sha = None
        get_resp = requests.get(url, headers=self.headers, params={"ref": self.branch})
        if get_resp.status_code == 200:
            sha = get_resp.json().get("sha")
        elif get_resp.status_code != 404:
            get_resp.raise_for_status()

        json_str = json.dumps(payload, indent=2, default=str)
        encoded_content = base64.b64encode(json_str.encode("utf-8")).decode("utf-8")

        body = {
            "message": commit_message,
            "content": encoded_content,
            "branch": self.branch,
        }
        if sha:
            body["sha"] = sha

        put_resp = requests.put(url, headers=self.headers, json=body)
        put_resp.raise_for_status()
        return put_resp.json()

    def save_positions(self, positions: list[dict], folder: str = "data/positions") -> dict:
        now = datetime.now(timezone.utc)
        date_str = now.strftime("%Y-%m-%d")

        wrapper = {
            "updated_at": now.isoformat(),
            "count": len(positions),
            "positions": positions,
        }

        daily_path = f"{folder}/{date_str}_positions.json"
        self._upsert_json_file(
            file_path=daily_path,
            payload=wrapper,
            commit_message=f"chore(positions): save daily snapshot for {date_str}",
        )

        latest_path = f"{folder}/latest.json"
        return self._upsert_json_file(
            file_path=latest_path,
            payload=wrapper,
            commit_message=f"chore(positions): update latest positions ({now.strftime('%H:%M UTC')})",
        )

    def save_research_snapshot(
        self,
        ticker_or_topic: str,
        snapshot_data: dict,
        folder: str = "data/research_snapshots",
    ) -> dict:
        now = datetime.now(timezone.utc)
        timestamp_slug = now.strftime("%Y%m%dT%H%M%SZ")
        clean_id = ticker_or_topic.upper().replace(" ", "_")

        wrapper = {
            "subject": ticker_or_topic,
            "captured_at": now.isoformat(),
            "data": snapshot_data,
        }

        file_path = f"{folder}/{clean_id}/{timestamp_slug}.json"
        return self._upsert_json_file(
            file_path=file_path,
            payload=wrapper,
            commit_message=f"docs(research): add snapshot for {clean_id} at {timestamp_slug}",
        )
