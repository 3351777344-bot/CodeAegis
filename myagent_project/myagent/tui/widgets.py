"""Purpose-built widgets for the CodeAegis evidence dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from rich.syntax import Syntax
from rich.text import Text
from textual.widgets import DirectoryTree, Static

from myagent.runtimes import (
    LifecycleStage,
    RuntimeEvent,
    RuntimeEventKind,
)


STAGE_LABELS = {
    LifecycleStage.UNDERSTAND: "SCAN",
    LifecycleStage.MODIFY: "PATCH",
    LifecycleStage.DIFF: "DIFF",
    LifecycleStage.TEST: "TEST",
    LifecycleStage.HEAL: "HEAL",
}


class MissionHeader(Static):
    """Compact identity/status band at the top of the dashboard."""

    def set_context(
        self,
        *,
        runtime_name: str,
        session_id: str,
        project_root: str,
        state: str = "READY",
    ) -> None:
        title = Text("◆ CODEAEGIS", style="bold #E8E3DA")
        title.append("  //  MISSION CONTROL", style="bold #D97757")
        title.append(f"\n{runtime_name.upper()}", style="bold #A6B68F")
        title.append(f"  ·  {state}", style="bold #D6A15D")
        title.append(f"  ·  SESSION {session_id}", style="#A49B8D")
        title.append(f"  ·  {project_root}", style="dim #A49B8D")
        self.update(title)


class EvidenceRail(Static):
    """Five-stage evidence chain driven by real RuntimeEvent objects."""

    can_focus = True

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.statuses = {stage: "pending" for stage in LifecycleStage}

    def reset(self) -> None:
        self.statuses = {stage: "pending" for stage in LifecycleStage}
        self.refresh()

    def observe(self, event: RuntimeEvent) -> None:
        stages = list(LifecycleStage)
        index = stages.index(event.stage)
        for prior in stages[:index]:
            if self.statuses[prior] in {"pending", "active"}:
                self.statuses[prior] = "passed"
        if event.kind is RuntimeEventKind.FAILED:
            self.statuses[event.stage] = "failed"
        elif event.kind is RuntimeEventKind.COMPLETED:
            self.statuses[event.stage] = "passed"
        else:
            current = self.statuses[event.stage]
            if current not in {"passed", "failed"}:
                self.statuses[event.stage] = "active"
        self.refresh()

    def finish(self, success: bool) -> None:
        active = [stage for stage, status in self.statuses.items() if status == "active"]
        if active:
            self.statuses[active[-1]] = "passed" if success else "failed"
        self.refresh()

    def render(self) -> Text:
        rail = Text("EVIDENCE  ", style="bold #A49B8D")
        stages = list(LifecycleStage)
        for index, stage in enumerate(stages):
            status = self.statuses[stage]
            glyph, style = {
                "pending": ("○", "dim #726C63"),
                "active": ("◉", "bold #D97757"),
                "passed": ("●", "bold #A6B68F"),
                "failed": ("×", "bold #D36B5D"),
            }[status]
            rail.append(f"{glyph} {STAGE_LABELS[stage]}", style=style)
            if index < len(stages) - 1:
                rail.append(" ─ ", style="dim #59544C")
        return rail


class ProjectTree(DirectoryTree):
    """Repository tree that omits internal and generated state."""

    IGNORED_NAMES = {
        ".git",
        ".codeaegis",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        "node_modules",
        "venv",
        ".venv",
    }

    def filter_paths(self, paths: Iterable[Path]) -> Iterable[Path]:
        return [
            path
            for path in paths
            if path.name not in self.IGNORED_NAMES and path.suffix != ".pyc"
        ]


class DiffViewer(Static):
    """Pinned syntax-highlighted unified diff review surface."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.last_diff = ""

    def show_empty(self) -> None:
        self.last_diff = ""
        self.update(
            Text(
                "No changes yet. Reviewable patches stay pinned here.",
                style="dim #A49B8D",
            )
        )

    def show_diff(self, diff_content: str) -> None:
        self.last_diff = diff_content
        self.update(
            Syntax(
                diff_content,
                "diff",
                theme="ansi_dark",
                word_wrap=True,
                background_color="#211F1C",
            )
        )
