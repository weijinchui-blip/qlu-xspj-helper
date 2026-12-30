"""由 core.js 生成 Tampermonkey/ScriptCat 用户脚本。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HEADER = """// ==UserScript==
// @name         齐鲁工业大学 · 评教助手（优秀/良好各半）
// @namespace    https://jw.qlu.edu.cn
// @version      1.2.0
// @description  在已登录的学生评教页面按优秀/良好各半批量填写，并按评分类型混档以通过校验
// @match        https://jw.qlu.edu.cn/jwglxt/xspjgl/xspj_cxXspjIndex.html*
// @run-at       document-idle
// @grant        none
// ==/UserScript==

/* 直接在评教页按 F12 → Console 粘贴本文件全文回车亦可运行。
 * 修改配置：在控制台先执行 window.QLU_XSPJ_CONFIG = { excellentRatio: 0.5, actionType: 'submit', comment: '' };
 */

"""


def main():
    core = (ROOT / "core.js").read_text(encoding="utf-8")
    out = ROOT / "userscript" / "qlu_xspj_all_excellent.user.js"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(HEADER + core, encoding="utf-8")
    print("generated:", out)


if __name__ == "__main__":
    main()
