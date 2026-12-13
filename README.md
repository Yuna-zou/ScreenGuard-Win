# ScreenGuard-Win

投屏 / 会议进行时，自动遮盖微信、钉钉、飞书、企业微信的聊天窗口，避免私聊内容被投到大屏上。

> 当前仅支持 **Windows**，因此仓库名为 `ScreenGuard-Win`。

## 直接下载（不需要懂代码）

**➡️ [下载最新版](https://github.com/Yuna-zou/ScreenGuard-Win/releases/latest)**

Windows 10 / 11（64 位），单文件绿色版，**不需要安装 Python，也不需要任何配置**。

下载后双击运行即可 —— 程序**没有主窗口**，启动后右下角托盘会出现一个盾牌图标，
所有操作都在托盘图标上（右键可打开设置或退出）。

首次运行 Windows 可能弹出「已保护你的电脑」，点击「更多信息」→「仍要运行」即可。
这是因为程序没有购买代码签名证书，并非程序有问题；源码完全公开，可以自行审查或编译。

## 界面预览

开会或投屏时，聊天窗口会被自动遮住；把鼠标移上去才会浮现解锁按钮：

![覆盖层效果](assets/overlay.png)

所有操作都在右下角托盘图标上：

<img src="assets/tray-menu.png" width="560" alt="托盘菜单">

设置窗口可以分别开关各应用、修改解锁码、调整遮挡颜色与透明度、设置开机自启：

<img src="assets/settings.png" width="360" alt="设置窗口">

## ⚠️ 使用边界（请先读这段）

本工具**只能**用于一个目的：在你自己投屏、共享屏幕、开视频会议时，保护**你自己的**聊天内容不外泄。

- ✅ 个人电脑上开会 / 投屏前防手滑
- ❌ 不得用于规避公司审计、监控或任何合规要求
- ❌ 不得用于隐藏违法违规行为的沟通记录
- ⚠️ 在受 IT 管理的公司设备上使用前，请先确认符合你所在组织的政策

作者不对使用后果承担责任。

## 它解决什么问题

准备投屏时，微信和钉钉的聊天窗口常常就摆在桌面上。手动一个个最小化很麻烦，而且会议中途弹出来的消息更危险。ScreenGuard 的做法是：**一旦检测到你正在开会或投屏，就自动给聊天窗口盖上一层遮挡**，需要看的时候再临时解锁。

## 工作原理

1. **检测触发条件**（满足任一即触发）
   - 会议软件进程在运行：腾讯会议、Zoom、Teams、飞书
   - 双屏处于「复制」模式（内容会同步显示到投影/外接屏）

2. **识别目标窗口**：遍历当前所有可见窗口，按 `TARGETS` 中配置的窗口类名与标题匹配。这里刻意做了区分——**只盖聊天窗口**，微信内置浏览器打开的文章页、文档页等不处理。

3. **盖上覆盖层**：为每个命中的窗口创建一个同尺寸、置顶的 tkinter 覆盖窗口，颜色和透明度可配置。

4. **临时解锁**：鼠标移入覆盖层会浮现「查看聊天内容」按钮，点击后（可要求输入验证码）遮挡暂时取消，到期自动重新锁定。

5. 系统托盘常驻，可随时开关、改设置、退出。

## 系统要求

- Windows 10 / 11（64 位）
- Python 3.9+（仅从源码运行需要）
- 不需要管理员权限（开机自启写的是当前用户注册表 `HKCU`，同样不需要提权）

## 快速开始

```bash
git clone https://github.com/Yuna-zou/ScreenGuard-Win.git
cd ScreenGuard-Win
pip install -r requirements.txt
python run.py
```

首次运行会在 `%LOCALAPPDATA%\ScreenGuard\` 下自动生成 `config.json` 和 `debug.log`。

> 注意：项目名是 `ScreenGuard-Win`，但程序内部的应用名仍是 `ScreenGuard`，所以配置目录是 `%LOCALAPPDATA%\ScreenGuard\`。这是为了与早期版本共用配置，不是笔误。

## 配置说明

配置存放在 `%LOCALAPPDATA%\ScreenGuard\config.json`，也可以在托盘菜单的「设置」里改。字段含义：

| 键 | 默认值 | 说明 |
|---|---|---|
| `protect_wechat` | `true` | 是否遮挡微信 |
| `protect_dingtalk` | `true` | 是否遮挡钉钉 |
| `protect_feishu` | `true` | 是否遮挡飞书 |
| `protect_wecom` | `true` | 是否遮挡企业微信 |
| `unlock_code` | `"0000"` | 解锁验证码，**请自行修改** |
| `unlock_code_required` | `false` | 解锁时是否必须输入验证码 |
| `relock_sec` | `60` | 解锁后多少秒自动重新遮挡 |
| `relock_enabled` | `false` | 是否启用自动重新遮挡 |
| `opacity` | `0.95` | 覆盖层不透明度（0–1） |
| `overlay_color` | `"#e8e8e8"` | 覆盖层颜色 |
| `auto_start` | `true` | 是否开机自启 |
| `enabled` | `true` | 总开关 |

参考样例见 `config.example.json`。

## 如何支持一个新应用（最常见的贡献方式）

微信和钉钉升级后窗口类名可能变化，这是本项目**最需要社区帮忙**的地方。加一个应用大致四步：

1. **摸清窗口特征**
   先跑 `python tools/diag.py` 看当前检测状态，或临时用 `GetClassNameW` / Spy++ 之类的工具，拿到目标窗口的**类名**和**标题**。

2. **把应用注册进 `TARGETS`**（`screenguard/detect.py`）
   ```python
   "your_app": {
       "name": "显示名",
       "classes": ["窗口类名"],
       "titles": ["标题关键词"],
       "cfg_key": "protect_your_app",
   },
   ```

3. **处理特殊窗口结构**
   如果目标应用是 Chromium 内核（像飞书那样），或者需要判断子窗口才认定是「聊天页」，就在 `find_targets()` 里为它加一个分支。

4. **补上会议软件 / 共享关键词**（如适用）
   - 会议软件进程名 → 加进 `MEETING_APPS`
   - 共享时窗口标题的特征词 → 加进 `SHARING_KEYWORDS`

最后别忘了在 `DEFAULTS` 里补默认开关，并在设置界面加上对应的勾选项。

## 构建 exe

```bash
pip install -r requirements-dev.txt
pyinstaller ScreenGuard.spec
```

产物在 `dist/ScreenGuard.exe`，单文件、无控制台窗口。

## 目录结构

```
ScreenGuard-Win/
├── screen_guard.py            # 入口：启动程序 + 兼容性重导出（供 tools/ 使用）
├── screenguard/               # 核心包
│   ├── constants.py           # 常量、运行时路径、调试日志
│   ├── config.py              # config.json 读写
│   ├── win32.py               # Win32 API 封装（窗口枚举 / 样式 / 显示设备）
│   ├── detect.py              # 检测逻辑：TARGETS、窗口识别、触发条件 ★最常改这里
│   ├── overlay.py             # 覆盖层：创建、跟随位置、解锁、移除
│   ├── app.py                 # MainApp 主循环（单实例 / 监控 / 自启 / 退出）
│   └── ui/
│       ├── tray.py            # 系统托盘
│       ├── settings.py        # 设置窗口
│       └── verify.py          # 解锁验证码窗口
├── run.py                     # 带崩溃日志的启动入口
├── ScreenGuard.spec           # PyInstaller 打包配置
├── config.example.json        # 配置样例
├── requirements.txt           # 运行时依赖
├── requirements-dev.txt       # 打包依赖
├── assets/                    # 可选资源（收款码不入库）
├── tests/
│   └── test_smoke.py          # 冒烟测试（不开界面、不碰真实配置）
└── tools/
    ├── diag.py                # 打印当前检测状态（会议/共享/复制模式）
    ├── test_detect.py         # 打印识别到的目标窗口列表
    ├── test_toggle.py         # 覆盖层 UI 试验
    └── crash_test.py          # 把 stdout 重定向到文件跑一遍，便于抓崩溃
```

> 拆分策略：先抽出不依赖界面的底层（常量 / 配置 / Win32 / 检测），再把 `MainApp` 按职责拆成若干 mixin（托盘、设置、解锁验证、覆盖层），由 `app.py` 组合成最终类。整个过程**只搬代码、不改逻辑**，方法体逐字节保持不变。

## 隐私与安全

- **不联网**：程序没有任何网络请求，不上传任何数据
- **不读取内容**：覆盖层只是同尺寸的窗口，程序不读取、不截图、不记录聊天内容
- **数据位置**：配置和日志都在 `%LOCALAPPDATA%\ScreenGuard\`
- **开机自启**：写当前用户注册表 `HKCU\...\Run`，不写系统级配置

## 已知限制

- 仅支持 Windows
- 依赖窗口标题和类名匹配，**目标应用一升级就可能失效**——这是设计上的脆弱点，欢迎提交修复
- 只在「会议软件运行中」或「双屏复制模式」时触发，其他场景不会遮挡
- 界面逻辑与主循环按职责拆在 `screenguard/ui/` 与 `screenguard/app.py`，各模块通过 mixin 组合，修改某一类功能时一般只需动一个文件

## 测试

提交 PR 前请先跑冒烟测试。它**不启动界面、也不读写你的真实配置**，几秒内验证核心逻辑：

```bash
python tests/test_smoke.py
```

全部通过时退出码为 0，末尾打印 `结果: 全部 N 项通过`。

它覆盖 15 项检查，包括：

- 常量与运行时路径是否正确（`CFG_DIR` 必须仍在 `%LOCALAPPDATA%\ScreenGuard\`，否则老用户配置会丢）
- `DEFAULTS` 字段完整性、默认值里不能残留个人解锁码
- `Config` 读写往返、坏 JSON 的容错
- Win32 层：虚拟屏幕矩形、矩形裁剪边界、窗口枚举
- **`TARGETS` 结构校验** —— 每个应用必须有 `name` / `classes` / `titles` / `cfg_key`，且 `cfg_key` 必须在 `DEFAULTS` 里存在（这是新增应用时最容易漏的一步）
- `find_targets()` 返回格式、各检测函数返回 bool、`should_protect` 真值表
- 入口文件是否正确重导出底层名字（保证 `tools/` 下的脚本不会失效）

> 若你的 Python 没装 tkinter，「入口层」那项会自动跳过并标注 `skip`，不算失败。

界面行为无法自动测，仍需人工验证：启动后确认托盘图标、设置窗口、以及开会话/复制模式时的覆盖层是否正常。

## 参与贡献

Issue 和 Pull Request 都欢迎。提交前请至少确认：

```bash
python tests/test_smoke.py
python -m py_compile screen_guard.py run.py
```

## License

[MIT](LICENSE)
