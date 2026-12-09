
import os
import re
import json
import requests
from bs4 import BeautifulSoup
from pathlib import Path

WIKI_URL = "https://wikiwiki.jp/nkoudhk/RecentChanges"
STATE_FILE = Path("state.json")
WEBHOOK_URL = os.environ["SLACK_WEBHOOK_URL"]

def load_state():
    if not STATE_FILE.exists():
        return {"initialized": False, "seen": []}

    return json.loads(STATE_FILE.read_text(encoding="utf-8"))

def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

def get_updates():
    response = requests.get(
        WIKI_URL,
        headers={"User-Agent": "NHighWikiNotifier/1.0"},
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    updates = {}

    for li in soup.find_all("li"):
        text = li.get_text(" ", strip=True)

        match = re.search(
            r"(\d{4}-\d{2}-\d{2}).*?(\d{2}:\d{2}:\d{2})",
            text
        )

        if not match:
            continue

        link = li.find("a", href=True)
        if not link:
            continue

        href = link["href"]

        if "/nkoudhk/" not in href:
            continue

        title = link.get_text(" ", strip=True)

        if not title:
            continue

        url = requests.compat.urljoin(WIKI_URL, href)
        timestamp = match.group(1) + " " + match.group(2)
        key = timestamp + "|" + url

        updates[key] = {
            "key": key,
            "title": title,
            "url": url,
            "timestamp": timestamp
        }

    return sorted(
        updates.values(),
        key=lambda x: x["timestamp"]
    )

def send_slack(update):
    message = (
        ":pencil: *N高大百科が更新されました*\n"
        f"*<{update['url']}|{update['title']}>*\n"
        f"更新日時：{update['timestamp']}"
    )

    response = requests.post(
        WEBHOOK_URL,
        json={"text": message},
        timeout=30
    )
    response.raise_for_status()

def main():
    state = load_state()
    updates = get_updates()

    if not updates:
        raise RuntimeError(
            "更新情報を取得できませんでした。"
            "ページの構造を確認してください。"
        )

    current_keys = [item["key"] for item in updates]

    # 初回は既存の更新を通知せず、基準だけ保存
    if not state["initialized"]:
        state["seen"] = current_keys[-500:]
        state["initialized"] = True
        save_state(state)
        print("初回登録完了。既存更新は通知しません。")
        return

    seen = set(state["seen"])
    new_updates = [
        item for item in updates
        if item["key"] not in seen
    ]

    # 古い更新から順番に通知
    for update in new_updates:
        send_slack(update)
        print("通知:", update["title"])

    state["seen"] = list(
        dict.fromkeys(
            state["seen"] + current_keys
        )
    )[-500:]

    save_state(state)

    print(f"処理完了。新規更新数: {len(new_updates)}")

if __name__ == "__main__":
    main()
