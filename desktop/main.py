"""齐鲁工业大学评教助手 · 桌面端启动器

用本机 Chrome/Edge 以持久化 profile 启动，等待用户完成统一身份认证后，
自动注入 core.js 并开始逐门填写与提交。
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

DEFAULT_URL = (
    "https://jw.qlu.edu.cn/jwglxt/xspjgl/xspj_cxXspjIndex.html"
    "?doType=details&gnmkdm=N401605&layout=default"
)
DEFAULT_CONFIG = {
    "url": DEFAULT_URL,
    "excellentRatio": 0.5,
    "actionType": "submit",
    "comment": "",
    "profile": "browser_profile",
    "channel": "chrome",
    "autoStart": True,
    "loginWaitSeconds": 600,
}


def log(msg):
    print("[qlu-xspj]", msg, flush=True)


def load_config(exe_dir):
    cfg = dict(DEFAULT_CONFIG)
    path = Path(exe_dir) / "config.json"
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for key in cfg:
                    if key in data:
                        cfg[key] = data[key]
            log("已读取 config.json")
        except Exception as exc:
            log("config.json 解析失败，使用默认配置：%s" % exc)
    return cfg


def find_core():
    """兼容 PyInstaller onefile 解包目录与源码直接运行两种布局。"""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "core.js")
    here = Path(__file__).resolve().parent
    candidates += [
        here / "core.js",
        here.parent / "core.js",
        Path(sys.executable).parent / "core.js",
        Path.cwd() / "core.js",
    ]
    for path in candidates:
        if path.is_file():
            return path.read_text(encoding="utf-8")
    raise FileNotFoundError("未找到 core.js，请确认与可执行文件同目录或已正确打包")


def launch_browser(pw, profile_dir, channel):
    kwargs = {"headless": False, "no_viewport": True, "args": ["--start-maximized"]}
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or \
        os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
    if proxy:
        # 环境存在代理时显式传给 Chromium，否则其直连外网会超时
        kwargs["proxy"] = {"server": proxy}
        no_proxy = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
        if no_proxy:
            kwargs["proxy"]["bypass"] = no_proxy
    for ch in dict.fromkeys([channel, "chrome", "msedge", None]):
        try:
            if ch:
                return pw.chromium.launch_persistent_context(
                    user_data_dir=str(profile_dir), channel=ch, **kwargs
                )
            return pw.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir), **kwargs
            )
        except Exception as exc:
            log("以 %s 启动失败：%s" % (ch or "内置 Chromium", exc))
    raise RuntimeError("没有可用的浏览器内核，请安装 Chrome 或 Edge")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    exe_dir = (
        Path(sys.executable).parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent.parent
    )
    cfg = load_config(exe_dir)

    parser = argparse.ArgumentParser(description="齐鲁工业大学评教助手")
    parser.add_argument("--url", default=cfg["url"])
    parser.add_argument("--ratio", type=float, default=cfg["excellentRatio"],
                        help="优秀占比，0.5 表示优秀/良好各半")
    parser.add_argument("--action", choices=["submit", "save"], default=cfg["actionType"],
                        help="submit=保存并提交，save=仅保存")
    parser.add_argument("--comment", default=cfg["comment"])
    parser.add_argument("--profile", default=cfg["profile"])
    parser.add_argument("--channel", choices=["chrome", "msedge"], default=cfg["channel"])
    parser.add_argument("--login-wait", type=int, default=cfg["loginWaitSeconds"])
    parser.add_argument("--no-auto-start", action="store_true",
                        help="注入后不自动点击开始，由用户手动点面板按钮")
    args = parser.parse_args()

    profile_dir = Path(args.profile)
    if not profile_dir.is_absolute():
        profile_dir = exe_dir / profile_dir
    profile_dir.mkdir(parents=True, exist_ok=True)

    core_js = find_core()
    js_config = json.dumps(
        {
            "actionType": args.action,
            "excellentRatio": args.ratio,
            "comment": args.comment,
        },
        ensure_ascii=False,
    )

    log("正在启动浏览器...")
    with sync_playwright() as pw:
        ctx = launch_browser(pw, profile_dir, args.channel)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on(
            "console",
            lambda m: log(m.text)
            if "[评教全优秀]" in m.text or "[页面提示]" in m.text
            else None,
        )

        try:
            page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
        except PlaywrightTimeoutError:
            log("页面打开超时，请检查校园网连通性")
            ctx.close()
            return

        deadline = time.time() + args.login_wait
        while "sso.qlu.edu.cn" in page.url and time.time() < deadline:
            log("请在浏览器窗口完成统一身份认证登录，登录成功后自动继续...")
            time.sleep(3)
        if "sso.qlu.edu.cn" in page.url:
            log("等待登录超时，已退出")
            ctx.close()
            return

        log("登录完成，等待评教列表加载...")
        try:
            page.wait_for_selector("#tempGrid", timeout=30000)
        except PlaywrightTimeoutError:
            log("未检测到 #tempGrid，当前地址：%s" % page.url)
            log("请确认已进入「学生评教」页面后重新运行")
            ctx.close()
            return

        page.evaluate("window.QLU_XSPJ_CONFIG = %s;" % js_config)
        page.evaluate(core_js)
        if args.autoStart and not args.no_auto_start:
            page.evaluate("(()=>{const b=document.getElementById('qlu-xspj-start');if(b)b.click();})()")
            log("已自动开始，进度见页面右上角面板；关闭浏览器即退出")
        else:
            log("脚本已注入，请点击页面右上角「开始」；关闭浏览器即退出")

        try:
            while not page.is_closed():
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        ctx.close()


if __name__ == "__main__":
    main()
