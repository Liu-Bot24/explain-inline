# explain-inline · 就地讲清楚

**一个让 Codex 在回答里把事情讲明白的技能。** 问原理，看它怎么变。找按钮，看真实界面上的标记。比版本，在同一位置切换。能用一句话答完的，就直接回答。

> 太阳越高，为什么影子越短？什么时候影子和杆子一样长？

![实际演示录屏。拖动太阳高度，光线越陡，影子越短。45° 时，1 米的杆子投下 1 米的影子。](docs/sun-shadow.gif)

阳光刚好擦过杆顶，落到地面的地方就是影子的尖端。太阳越高，落点越靠近杆脚。**到 45° 时，影子和杆子一样长。**

页面里的动图录自实际回答。支持 `visualize` 的 Codex 客户端里，你可以直接拖动滑块、切换视图。纯文字环境也能使用讲解功能。仓库不含 `visualize` 插件。

## 安装并试用

把下面这句话发给 Codex。

```text
请从 https://github.com/Liu-Bot24/explain-inline 安装 skills/explain-inline 到我的用户技能目录。如果已有同名技能，先告诉我，不要覆盖。
```

打开新会话，输入 `$explain-inline` 加上你的问题。可以先试这句。

```text
$explain-inline 跑步时超过了第二名，我现在是第几名？
```

**第二名。** 原来的第一名还在你前面。

<details>
<summary>手动安装，或检查为什么没有出现</summary>

先下载或克隆仓库，在仓库根目录执行。安装时只需复制 [skills/explain-inline](skills/explain-inline) 整个目录。已有同名目录时下面的命令会停止。

**Windows · PowerShell**

```powershell
$dest = Join-Path $HOME '.agents\skills\explain-inline'
if (Test-Path -LiteralPath $dest) { throw "已存在 $dest" }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
Copy-Item -LiteralPath '.\skills\explain-inline' -Destination $dest -Recurse
```

**macOS / Linux**

```sh
dest="$HOME/.agents/skills/explain-inline"
if [ -e "$dest" ] || [ -L "$dest" ]; then
  echo "已存在 $dest"
else
  mkdir -p "$HOME/.agents/skills" && cp -R skills/explain-inline "$dest"
fi
```

确认安装目录里直接包含 `SKILL.md`、`agents`、`assets` 和 `scripts`，没有多套一层文件夹。如果已经安装在其他技能目录，保留一份即可。仍未出现时重启 Codex。

</details>

### 不想每次都点名？

Codex 可以自行选择技能，但不保证每次都会选中。想让讲解时都采用这种方式，可以把下面这段加到你的全局或项目级 `AGENTS.md`，保留原有内容。

```text
需要解释、比较或展示改动时，先读取并使用当前的 explain-inline 技能。能一眼看明白的，先展示实际结果。当前客户端支持内嵌且 visualize 可用时，直接把图示和演示放在回答里。否则用可显示的真实图片或简短说明讲清楚。
```

安装技能本身不会修改全局设置。只想对一个项目生效，就写在该项目里。参见 [Codex 技能说明](https://learn.chatgpt.com/docs/build-skills)。

## 两个实际例子

### 找到藏起来的设置

> 纯净翻译的悬停翻译，为什么找不到调整按住时长的地方？

![纯净翻译 1.1.5 实际设置页。左侧选中交互与快捷键，右侧选择 Alt 后，按住时长输入框出现在下方。](docs/settings.png)

默认关闭时，这一项会隐藏。在「交互与快捷键」里找到「悬停翻译」，选一个按键，下面就会出现「按住时长」。

需要指路时，提供对应版本的截图，或让 Codex 在有权限的项目里查看真实界面。看不到的地方会说明，不会拿另一套界面顶替。

### 看清同一张卡片改了哪里

> 两版都是同一份数据，为什么标题里的 29 变成了 30？

![同一张任务榜首卡片在原位切换。框内从按单个型号计数改为按厂商汇总，第一行从 29 项变成 30 项。](docs/same-place.gif)

原图只计算一个型号。改后按厂商汇总，把另一个型号拿到第一的那一项也算进去了。**变的是统计口径。**

## 运行条件

| 需要做什么 | 需要准备什么 |
| --- | --- |
| 直接讲解 | 支持本地技能的 Codex，无需 Python |
| 内嵌图示、可切换的对照、交互演示 | 客户端支持内嵌并且能使用 `visualize` |
| 给已有截图加标记 | Python 3.10+，仅用标准库 |
| 自动检查布局 | Python 3.10+、Playwright、Chromium 或 Chrome，以及可信的 `visualize` 渲染器 |

<details>
<summary>手动使用辅助脚本和调整预览时限</summary>

日常使用直接提问即可，Codex 按需调用工具。下面仅供手动试用或排查。请在自己的工作目录运行，截图、清单和生成文件都留在技能目录之外。示例沿用上面的手动安装路径。如实际路径不同，请替换脚本路径。系统命令是 `python3` 时，将 `python` 换成 `python3`。

**准备截图。** 图片会原样嵌入 HTML，标记框不会遮住隐私信息。先确认截图内容可以展示。把 PNG、JPEG 或 WebP 图片和 `screens.json` 放在同一目录。以下两种格式任选一种。

并排标注时，`rect` 依次为左边距、上边距、框宽和框高占原图宽或高的比例。省略就不画框。可选的 `width` 限制显示宽度。`narrow` 可指定单独的窄屏截图和标记。

```json
[
  {"file": "menu.png", "label": "交互与快捷键", "rect": [0, 0.515, 1, 0.243], "width": 202},
  {"file": "panel.png", "label": "按住时长", "rect": [0.518, 0.702, 0.444, 0.164],
   "narrow": {"file": "phone.png", "rect": [0.073, 0.799, 0.853, 0.117]}}
]
```

原位切换时，每个视图用不同名称。`initial` 指定初始视图，省略则显示第一项。

```json
{
  "initial": "按厂商",
  "views": [
    {"label": "按型号", "frames": [{"file": "old.webp", "label": "单个型号"}]},
    {"label": "按厂商", "frames": [{"file": "new.webp", "label": "同一厂商的型号合计"}]}
  ]
}
```

**生成片段。** 下面的命令适用于 PowerShell 和常见的 macOS / Linux shell。输出名使用小写英文、数字和连字符。已有文件不会被覆盖。片段必须小于 1 MB，超限时请选取更小的真实画面区域。

```sh
python -B "$HOME/.agents/skills/explain-inline/scripts/guide.py" screens.json settings-view.html
```

**本地预览。** 在自己的 Python 环境里安装 Playwright。已有 Chrome 时，可跳过下载 Chromium，使用 `--browser chrome`。

```sh
python -m pip install playwright
python -m playwright install chromium
python -B "$HOME/.agents/skills/explain-inline/scripts/check_visual.py" settings-view.html
```

脚本需要加载 `visualize` 技能里的 `scripts/render.py`。只使用可信的安装目录。优先使用第二个位置参数，然后是 `VISUALIZE_SKILL_DIR`，最后尝试自动查找唯一的缓存版本。安装了多版时请指定当前目录。预览截图默认保存在每次新建的系统临时目录，终端会显示位置。可用 `--out` 指定自己的目录。

**调整超时。** 三个时限独立设置，单位为秒，均须为有限正数。总时限包括准备工作，浏览器冷启动较慢时请同时调高总时限和启动时限。为了正常退出，驱动握手和清理可能让命令稍晚返回。

| 时限 | 默认 | 命令行参数 | 环境变量 |
| --- | ---: | --- | --- |
| 整体预览 | 6 | `--timeout` | `EXPLAIN_INLINE_TIMEOUT` |
| 浏览器启动 | 2.8 | `--launch-timeout` | `EXPLAIN_INLINE_LAUNCH_TIMEOUT` |
| 单次页面操作 | 2 | `--action-timeout` | `EXPLAIN_INLINE_ACTION_TIMEOUT` |

命令行优先于环境变量，未设置时用默认值。下面的例子只改变本次运行。请将第二个路径替换为实际的 `visualize` 技能目录。

```sh
python -B "$HOME/.agents/skills/explain-inline/scripts/check_visual.py" settings-view.html "/path/to/visualize" --browser chrome --out previews --timeout 15 --launch-timeout 6 --action-timeout 4
```

脚本在离线无头浏览器里分别检查宽屏浅色和窄屏深色，依次打开本工具生成的各个视图。退出码 `0` 表示自动检查没有发现布局问题，`1` 表示需要回看，`2` 表示参数有误或预览未完成。依赖网络的组件可能无法在离线环境加载。仍需对照原件，核实实际操作结果。

</details>

## 许可证

[MIT](LICENSE) · 1.0.0

## 友情链接

- [LINUX DO](https://linux.do/) — 新的理想型社区
