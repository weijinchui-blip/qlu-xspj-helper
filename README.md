# qlu-xspj-helper

齐鲁工业大学教务系统学生评教助手。按优秀/良好各半自动填写各评分类型，单门保存并提交，自动翻页处理全部待评课程。

核心逻辑 `core.js` 同时供两种载体使用：**桌面 exe**（Playwright 驱动本机 Chrome/Edge，登录一次后全自动）与**浏览器用户脚本**（Tampermonkey / ScriptCat / F12 控制台）。

## 目录结构

```
qlu-xspj-helper/
├── core.js                        # 共用核心逻辑（评分类型分组、混档分配、保存提交、弹窗识别）
├── config.json                    # 桌面端配置（与 exe 同目录，可随时修改）
├── userscript/
│   └── qlu_xspj_all_excellent.user.js  # 生成的浏览器用户脚本
├── desktop/main.py                # 桌面端入口：启动浏览器 → 等待 SSO 登录 → 注入 core.js
├── build/
│   ├── build_userscript.py        # 从 core.js 生成用户脚本
│   ├── build_exe.bat              # PyInstaller 打包为单文件 exe
│   └── publish_github.py          # 创建 GitHub 仓库并推送
└── dist/                          # 构建产物（已 gitignore）
```

## 使用方式

### 方式一：桌面 exe

1. 从 GitHub Releases 下载 `qlu-xspj-helper.exe` 与 `config.json` 放在同一目录（或使用本地 `dist/`），双击 exe（首次运行会在同目录创建 `browser_profile/` 保存登录态）。
2. 在弹出的 Chrome 窗口完成统一身份认证；后续运行复用登录态，无需重复登录。
3. 进入评教页后自动注入并点击「开始」，进度见页面右上角面板和 exe 终端日志。
4. 关闭浏览器窗口即退出。

参数覆盖示例：

```bat
qlu-xspj-helper.exe --ratio 0.7 --action save --channel msedge
```

### 方式二：浏览器用户脚本

安装 Tampermonkey 或 ScriptCat，新建脚本并粘贴 `userscript/qlu_xspj_all_excellent.user.js` 全文；打开评教页后点右上角「开始」。

不装扩展也可以：登录并打开评教页 → `F12` → Console → 粘贴全文回车 → 点「开始」。

运行前可在控制台覆盖配置：

```js
window.QLU_XSPJ_CONFIG = { excellentRatio: 0.5, actionType: 'submit', comment: '' };
```

## 配置说明

`config.json` 字段（命令行参数优先级更高）：

| 字段 | 默认值 | 说明 |
|---|---|---|
| `url` | 齐鲁工业大学评教页 | 目标地址 |
| `excellentRatio` | `0.5` | 优秀占比；`0.5` 为优秀/良好各半，`1` 全优秀，`0` 全良好 |
| `actionType` | `submit` | `submit` 保存并提交；`save` 仅保存 |
| `comment` | `""` | 自定义评语，空字符串不填 |
| `profile` | `browser_profile` | 浏览器持久化数据目录 |
| `channel` | `chrome` | `chrome` 或 `msedge`，失败自动回退 |
| `autoStart` | `true` | 注入后是否自动点击「开始」 |
| `loginWaitSeconds` | `600` | 等待 SSO 登录的超时秒数 |

## 评分分配规则

学校系统限制「同一评分类型不可全部选择同一评分项」，因此脚本先按页面一级指标把题目切成评分类型分组，再在**每组内部**按比例分散优秀与良好，并在题数 ≥2 时强制至少留 1 题良好。例如 `excellentRatio=0.5` 时 10 题组为 `良优良优良优良优良优`（优 5 / 良 5），3 题组为 `良优优`（优 2 / 良 1）。

提交后脚本读取弹窗文案：成功弹窗自动关闭并进入下一门；出现「不可/不能/失败」等错误文案立即停止并在日志显示原文。

## 构建

需要 Python 3.10+、Playwright、PyInstaller 以及本机 Chrome 或 Edge：

```bat
pip install -r desktop\requirements.txt
python build\build_userscript.py
build\build_exe.bat
```

产物：`dist/qlu-xspj-helper.exe`、`dist/config.json`。

## 发布到 GitHub

```bat
set GH_TOKEN=你的_Personal_Access_Token_需_repo权限
python build\publish_github.py
```

脚本会完成 `gh` 认证、创建公开仓库 `qlu-xspj-helper`、初始化 git 并推送 `main` 分支；仓库已存在时直接推送。

## License

MIT
