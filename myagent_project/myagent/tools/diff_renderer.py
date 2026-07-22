"""Diff 高亮渲染 —— 将 unified diff 在终端用 Rich 彩色展示。

颜色方案:
  --- a/file  /  +++ b/file  →  粗体白色
  @@ hunk @@               →  黄色
  + 新增行                 →  绿色前景 + 浅绿背景
  - 删除行                 →  红色前景 + 浅红背景
   上下文行                 →  默认颜色

不注册到 tools 字典，由 patch_tools / self_healing_loop 直接导入。
"""

from rich.console import Console
from rich.style import Style
from rich.text import Text
from rich.panel import Panel
from rich.syntax import Syntax

console = Console()

# ── 颜色风格定义 ──────────────────────────────────────────────────
STYLE_FILE_HEADER = Style(bold=True, color="white")
STYLE_HUNK_HEADER = Style(color="yellow")
STYLE_ADDED = Style(color="green", bold=True)
STYLE_REMOVED = Style(color="red", bold=True)

# ── 渲染阈值 ──────────────────────────────────────────────────────
MAX_DIFF_LINES = 200  # 超过此行数的 diff 截断展示


def render_diff(diff_content: str) -> None:
    """将 unified diff 内容用 Rich 高亮渲染到终端。

    Args:
        diff_content: unified diff 格式的完整补丁字符串。
    """
    if not diff_content or not diff_content.strip():
        console.print("[dim]（空 diff，无变更）[/]")
        return

    lines = diff_content.splitlines()
    total_lines = len(lines)

    # ── 长 diff 截断 ──────────────────────────────────────────
    if total_lines > MAX_DIFF_LINES:
        lines = lines[:MAX_DIFF_LINES]
        truncated = True
    else:
        truncated = False

    # ── 按文件分段渲染 ────────────────────────────────────────
    file_sections = _split_by_file(lines)

    for file_header, file_lines in file_sections:
        panel_lines: list[Text] = []
        file_title = ""

        # 第一行：--- a/xxx
        if file_header:
            panel_lines.append(Text(file_header, style=STYLE_FILE_HEADER))

        for line in file_lines:
            if not line:
                panel_lines.append(Text(""))
                continue

            # hunk 头 @@ ... @@
            if line.startswith("@@"):
                panel_lines.append(Text(line, style=STYLE_HUNK_HEADER))
                continue

            # +++ b/xxx
            if line.startswith("+++"):
                file_title = line[4:].strip()  # 取文件名作为 Panel 标题
                panel_lines.append(Text(line, style=STYLE_FILE_HEADER))
                continue

            # 普通行
            if line.startswith("+"):
                panel_lines.append(Text(line, style=STYLE_ADDED))
            elif line.startswith("-"):
                panel_lines.append(Text(line, style=STYLE_REMOVED))
            else:
                panel_lines.append(Text(line))

        # ── 组装 Panel ────────────────────────────────────────
        if not file_title:
            file_title = "(unknown file)"

        panel_content = Text("\n").join(panel_lines) if panel_lines else Text("")
        console.print(Panel(
            panel_content,
            title=f"[Diff] {file_title}",
            border_style="blue",
            title_align="left",
            padding=(0, 1),
        ))
        console.print()  # 文件间空行

    if truncated:
        console.print(
            f"[dim]... (diff 共 {total_lines} 行，仅展示前 {MAX_DIFF_LINES} 行)[/]"
        )


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------

def _split_by_file(lines: list[str]) -> list[tuple[str | None, list[str]]]:
    """将 diff 行按 '--- a/xxx' 分割为 (file_header, file_lines) 段。

    Returns:
        每个元素为 (---行内容, 该文件相关行列表) 的列表。
        没有 --- 行时 file_header 为 None。
    """
    sections: list[tuple[str | None, list[str]]] = []
    current_header: str | None = None
    current_lines: list[str] = []

    for line in lines:
        if line.startswith("--- "):
            # 保存上一段
            if current_header is not None or current_lines:
                sections.append((current_header, current_lines))
            current_header = line
            current_lines = []
        else:
            current_lines.append(line)

    # 最后一段
    if current_header is not None or current_lines:
        sections.append((current_header, current_lines))

    return sections


def render_diff_summary(diff_content: str) -> str:
    """返回 diff 的简要摘要（文件列表 + 增删行数），用于审批面板。

    Args:
        diff_content: unified diff 字符串。

    Returns:
        简短的摘要文本。
    """
    if not diff_content or not diff_content.strip():
        return "（无变更）"

    lines = diff_content.splitlines()
    files: set[str] = set()
    added = 0
    removed = 0

    for line in lines:
        if line.startswith("+++ b/"):
            files.add(line[6:].strip())
        elif line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1

    file_list = ", ".join(sorted(files)) if files else "?"
    return f"文件: {file_list}  |  +{added} / -{removed} 行"
