"""Submodule tree visualization and quick repository switcher view."""

from __future__ import annotations
import os
from typing import Callable, List, Optional
import dearpygui.dearpygui as dpg
from clankit.git.models import SubmoduleInfo, SubmoduleTreeNode
from clankit.git.parser import build_submodule_tree
from clankit.ui.theme import SourceTreeColors, create_primary_button_theme


class SubmodulesViewComponent:
    """Renders an interactive hierarchical tree of Git submodules with Open/Init controls."""

    def __init__(
        self,
        parent_tag: str,
        on_open_submodule: Callable[[SubmoduleInfo], None],
        on_init_submodule: Callable[[Optional[SubmoduleInfo]], None],
        on_open_parent_repo: Optional[Callable[[], None]] = None,
        tag: str = "submodules_view_container",
    ):
        self.parent_tag = parent_tag
        self.on_open_submodule = on_open_submodule
        self.on_init_submodule = on_init_submodule
        self.on_open_parent_repo = on_open_parent_repo
        self.tag = tag

        self.summary_text_tag = "submodules_summary_text"
        self.parent_repo_btn_tag = "submodules_parent_repo_btn"
        self.update_all_btn_tag = "submodules_update_all_btn"
        self.tree_container_tag = "submodules_tree_container"

        self.submodules: List[SubmoduleInfo] = []
        self.repo_root: str = ""
        self.superproject_root: Optional[str] = None
        self._primary_theme: Optional[str] = None

    def build(self) -> None:
        """Construct the submodules tree view layout."""
        self._primary_theme = create_primary_button_theme()

        with dpg.child_window(parent=self.parent_tag, tag=self.tag, border=False, show=False):
            # Header & Action bar
            with dpg.group(horizontal=True):
                dpg.add_text("Submodules Tree", color=SourceTreeColors.TEXT_WHITE)
                dpg.add_spacer(width=8)
                dpg.add_text("", tag=self.summary_text_tag, color=SourceTreeColors.TEXT_MUTED)
                dpg.add_spacer(width=16)
                dpg.add_button(
                    label="Update All (--init --recursive)",
                    tag=self.update_all_btn_tag,
                    callback=lambda: self.on_init_submodule(None),
                )
                dpg.add_button(
                    label="Open Parent Repo",
                    tag=self.parent_repo_btn_tag,
                    show=False,
                    callback=self._handle_open_parent,
                )

            dpg.add_spacer(height=4)
            dpg.add_separator()
            dpg.add_spacer(height=4)

            # Tree visualization canvas
            with dpg.child_window(tag=self.tree_container_tag, height=-1, border=True):
                dpg.add_text("No submodules configured.", color=SourceTreeColors.TEXT_MUTED)

    def _handle_open_parent(self) -> None:
        if self.on_open_parent_repo:
            self.on_open_parent_repo()

    def reset(self) -> None:
        """Reset state when switching repositories."""
        self.submodules = []
        self.repo_root = ""
        self.superproject_root = None
        if dpg.does_item_exist(self.tree_container_tag):
            dpg.delete_item(self.tree_container_tag, children_only=True)
            dpg.add_text("Loading submodules...", parent=self.tree_container_tag, color=SourceTreeColors.TEXT_MUTED)

    def update_data(
        self,
        repo_root: str,
        submodules: List[SubmoduleInfo],
        superproject_root: Optional[str] = None,
    ) -> None:
        """Rebuild the interactive submodule tree visualization."""
        self.repo_root = repo_root
        self.submodules = submodules
        self.superproject_root = superproject_root

        # Update summary counts
        total = len(submodules)
        uninit = sum(1 for s in submodules if not s.is_initialized)
        dirty = sum(1 for s in submodules if s.is_dirty)
        conflicts = sum(1 for s in submodules if s.is_conflict)

        if total == 0:
            summary = "No submodules in this repository"
        else:
            parts = [f"{total} submodule" + ("s" if total != 1 else "")]
            if dirty:
                parts.append(f"{dirty} modified")
            if uninit:
                parts.append(f"{uninit} uninitialized")
            if conflicts:
                parts.append(f"{conflicts} conflict")
            summary = " | ".join(parts)

        if dpg.does_item_exist(self.summary_text_tag):
            dpg.set_value(self.summary_text_tag, summary)

        if dpg.does_item_exist(self.parent_repo_btn_tag):
            if superproject_root:
                dpg.show_item(self.parent_repo_btn_tag)
            else:
                dpg.hide_item(self.parent_repo_btn_tag)

        if dpg.does_item_exist(self.update_all_btn_tag):
            dpg.configure_item(self.update_all_btn_tag, enabled=(total > 0))

        # Rebuild tree contents
        if not dpg.does_item_exist(self.tree_container_tag):
            return
        dpg.delete_item(self.tree_container_tag, children_only=True)

        repo_name = os.path.basename(repo_root) or repo_root
        if not submodules:
            dpg.add_text(
                f"Repository '{repo_name}' has no submodules.",
                parent=self.tree_container_tag,
                color=SourceTreeColors.TEXT_MUTED,
            )
            if superproject_root:
                dpg.add_spacer(height=8, parent=self.tree_container_tag)
                with dpg.group(parent=self.tree_container_tag, horizontal=True):
                    dpg.add_text(
                        f"This repository is a submodule of: {superproject_root}",
                        color=SourceTreeColors.TEXT_NORMAL,
                    )
                    btn_parent = dpg.add_button(
                        label="Open Parent Repo",
                        callback=self._handle_open_parent,
                    )
                    if self._primary_theme:
                        dpg.bind_item_theme(btn_parent, self._primary_theme)
            return

        # Root repository header node
        with dpg.tree_node(
            parent=self.tree_container_tag,
            label=f"[Repository] {repo_name} ({total})",
            default_open=True,
        ) as root_node:
            tree_roots = build_submodule_tree(submodules)
            for node in tree_roots:
                self._render_tree_node(parent=root_node, node=node)

    def _render_tree_node(self, parent: int | str, node: SubmoduleTreeNode) -> None:
        if not node.is_submodule:
            # Intermediate directory grouping node
            with dpg.tree_node(parent=parent, label=f"{node.label}/", default_open=True) as dir_node:
                for child in node.children:
                    self._render_tree_node(parent=dir_node, node=child)
            return

        sub = node.submodule
        assert sub is not None
        status_color = self._get_status_color(sub)

        row_group = dpg.add_group(parent=parent, horizontal=True)
        if sub.is_initialized:
            open_btn = dpg.add_button(
                parent=row_group,
                label="Open",
                width=58,
                user_data=sub,
                callback=lambda s, a, u: self.on_open_submodule(u),
            )
            if self._primary_theme:
                dpg.bind_item_theme(open_btn, self._primary_theme)
            with dpg.tooltip(open_btn):
                dpg.add_text(f"Open submodule '{sub.path}' in this Clankit window")
        else:
            init_btn = dpg.add_button(
                parent=row_group,
                label="Init",
                width=58,
                user_data=sub,
                callback=lambda s, a, u: self.on_init_submodule(u),
            )
            with dpg.tooltip(init_btn):
                dpg.add_text(f"Initialize submodule '{sub.path}' (git submodule update --init)")

        dpg.add_text(f"[{sub.status_label}]", parent=row_group, color=status_color)
        dpg.add_text(node.label, parent=row_group, color=SourceTreeColors.TEXT_WHITE)
        if sub.short_hash:
            dpg.add_text(f"@{sub.short_hash}", parent=row_group, color=SourceTreeColors.DIFF_HEADER_TEXT)
        if sub.describe:
            dpg.add_text(f"({sub.describe})", parent=row_group, color=SourceTreeColors.PRIMARY_HOVER)
        dpg.add_text(f"  {sub.path}", parent=row_group, color=SourceTreeColors.TEXT_MUTED)

        # Render any nested submodules under this submodule
        if node.children:
            nested_count = self._count_submodules(node.children)
            with dpg.tree_node(
                parent=parent,
                label=f"{node.label} nested submodules ({nested_count})",
                default_open=True,
            ) as nested_node:
                for child in node.children:
                    self._render_tree_node(parent=nested_node, node=child)

    def _count_submodules(self, nodes: List[SubmoduleTreeNode]) -> int:
        count = 0
        for n in nodes:
            if n.is_submodule:
                count += 1
            count += self._count_submodules(n.children)
        return count

    def _get_status_color(self, sub: SubmoduleInfo) -> tuple:
        if sub.is_conflict:
            return SourceTreeColors.STATUS_CONFLICT
        if sub.is_dirty:
            return SourceTreeColors.STATUS_MODIFIED
        if not sub.is_initialized:
            return SourceTreeColors.TEXT_MUTED
        return SourceTreeColors.STATUS_ADDED
