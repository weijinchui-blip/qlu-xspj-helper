"""创建 GitHub 公开仓库并推送当前项目。

认证优先级：已登录的 gh CLI > GH_TOKEN 环境变量 > 本机 git credential。
"""

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = os.environ.get("GH_REPO", "qlu-xspj-helper")


def run(cmd, *, input_text=None, check=True):
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        input=input_text,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if proc.stdout:
        print(proc.stdout.strip(), flush=True)
    if proc.stderr:
        print(proc.stderr.strip(), file=sys.stderr, flush=True)
    if check and proc.returncode != 0:
        raise SystemExit(proc.returncode)
    return proc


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


def api_json(url, token, *, method="GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "qlu-xspj-helper-publish",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main():
    auth = run(["gh", "auth", "status"], check=False)
    token = os.environ.get("GH_TOKEN", "").strip() or git_token()
    if auth.returncode != 0 and not token:
        raise SystemExit("未找到 GitHub 凭据：请执行 gh auth login 或设置 GH_TOKEN")

    run(["git", "init", "-b", "main"], check=False)
    run(["git", "add", "."])
    status = run(["git", "status", "--porcelain"])
    if status.stdout.strip():
        run(["git", "commit", "-m", "feat: qlu xspj helper (userscript + desktop exe)"])

    login = ""
    if auth.returncode == 0:
        created = run(
            ["gh", "repo", "create", REPO, "--public", "--source=.", "--remote=origin", "--push"],
            check=False,
        )
        if created.returncode == 0:
            login = run(["gh", "api", "user", "--jq", ".login"]).stdout.strip()
            print("完成：https://github.com/%s/%s" % (login, REPO))
            return
    else:
        user = api_json("https://api.github.com/user", token)
        login = user["login"]
        try:
            repo = api_json(
                "https://api.github.com/user/repos",
                token,
                method="POST",
                payload={"name": REPO, "public": True, "auto_init": False},
            )
            print("已创建仓库：" + repo["html_url"])
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            if exc.code != 422 or "already exists" not in body.lower():
                raise SystemExit("创建仓库失败：HTTP %s %s" % (exc.code, body[:300]))
            print("仓库已存在，继续推送")

    remote = "https://github.com/%s/%s.git" % (login, REPO)
    run(["git", "remote", "add", "origin", remote], check=False)
    run(["git", "remote", "set-url", "origin", remote])
    run(["git", "push", "-u", "origin", "main"])
    print("完成：" + remote)


if __name__ == "__main__":
    main()
