"""把 dist 下的 exe 与 config.json 发布为 GitHub Release 附件。"""

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OWNER = os.environ.get("GH_OWNER", "weijinchui-blip")
REPO = os.environ.get("GH_REPO", "qlu-xspj-helper")
TAG = sys.argv[1] if len(sys.argv) > 1 else "v1.2.0"


def git_token():
    proc = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True,
        capture_output=True,
    )
    for line in proc.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return ""


def request(url, token, *, body=None, method=None, content_type=None):
    req = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "qlu-xspj-helper-release",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    if content_type:
        req.add_header("Content-Type", content_type)
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


def main():
    token = os.environ.get("GH_TOKEN", "").strip() or git_token()
    if not token:
        raise SystemExit("未找到 GitHub 凭据")

    api = "https://api.github.com/repos/%s/%s" % (OWNER, REPO)
    try:
        release = request(
            api + "/releases",
            token,
            body=json.dumps({
                "tag_name": TAG,
                "name": TAG + " - Windows 桌面版",
                "body": "齐鲁工业大学评教助手。下载 qlu-xspj-helper.exe 与 config.json 放在同一目录，双击运行。",
                "draft": False,
                "prerelease": False,
            }).encode("utf-8"),
            method="POST",
            content_type="application/json",
        )
    except urllib.error.HTTPError as exc:
        if exc.code != 422:
            raise
        release = request(api + "/releases/tags/" + TAG, token)

    assets = request(api + "/releases/%d/assets" % release["id"], token)
    for name in ("qlu-xspj-helper.exe", "config.json"):
        path = ROOT / "dist" / name
        if not path.is_file():
            raise SystemExit("缺少文件：" + str(path))
        for old in assets:
            if old["name"] == name:
                request(api + "/releases/assets/%d" % old["id"], token, method="DELETE")
        upload_url = release["upload_url"].split("{", 1)[0] + "?name=" + name
        data = path.read_bytes()
        result = request(
            upload_url,
            token,
            body=data,
            method="POST",
            content_type="application/octet-stream",
        )
        print("上传完成：%s (%d bytes) -> %s" % (name, len(data), result["browser_download_url"]))
    print("Release:", release["html_url"])


if __name__ == "__main__":
    main()
