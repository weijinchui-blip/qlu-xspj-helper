"""创建 GitHub 公开仓库并推送当前项目；支持 GH_TOKEN 环境变量自动认证。"""

import os
import subprocess
import sys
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


def main():
    auth = run(["gh", "auth", "status"], check=False)
    if auth.returncode != 0:
        token = os.environ.get("GH_TOKEN", "").strip()
        if not token:
            raise SystemExit(
                "未登录 GitHub。请设置 GH_TOKEN 环境变量（需 repo 权限）后重新运行，"
                "或先执行 gh auth login"
            )
        run(["gh", "auth", "login", "--with-token"], input_text=token + "\n")

    run(["git", "init", "-b", "main"], check=False)
    run(["git", "add", "."])
    status = run(["git", "status", "--porcelain"])
    if status.stdout.strip():
        run(["git", "commit", "-m", "feat: qlu xspj helper (userscript + desktop exe)"])

    created = run(
        ["gh", "repo", "create", REPO, "--public", "--source=.", "--remote=origin", "--push"],
        check=False,
    )
    if created.returncode != 0:
        print("仓库可能已存在，尝试直接推送 origin/main", flush=True)
        run(["git", "push", "-u", "origin", "main"])
    print("完成：https://github.com/%s/%s" % (
        run(["gh", "api", "user", "--jq", ".login"]).stdout.strip(), REPO
    ))


if __name__ == "__main__":
    main()
