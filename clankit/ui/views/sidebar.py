"""Left navigation sidebar matching SourceTree workspace hierarchy."""

from __future__ import annotations
from typing import Callable, List, Optional
import dearpygui.dearpygui as dpg
from clankit.git.models import BranchInfo, RepoStatus, StashInfo, SubmoduleInfo, SubmoduleTreeNode, TagInfo
from clankit.git.parser import build_submodule_tree
from clankit.ui.theme import SourceTreeColors, create_danger_button_theme, create_primary_button_theme


class SidebarComponent:
    """Renders the left navigation sidebar (Workspace, Branches, Remotes, Submodules, Stashes, Tags)."""

    SIDEBAR_WIDTH = 268
    BRANCH_SELECTABLE_WIDTH = 172
    CURRENT_BRANCH_SELECTABLE_WIDTH = 212
    DELETE_BTN_WIDTH = 34
    SUBMODULE_BTN_WIDTH = 44

    def __init__(
        self,
        parent_tag: str,
        on_select_view: Callable[[str], None],  # 'status', 'history', or 'submodules'
        on_checkout_branch: Callable[[str], None],
        on_delete_branch: Callable[[str], None],
        on_pop_stash: Callable[[str], None],
        on_drop_stash: Callable[[str], None],
        on_checkout_remote_branch: Optional[Callable[[BranchInfo], None]] = None,
        on_open_submodule: Optional[Callable[[SubmoduleInfo], None]] = None,
        on_init_submodule: Optional[Callable[[SubmoduleInfo], None]] = None,
        tag: str = "sidebar_container",
    ):
        self.parent_tag = parent_tag
        self.on_select_view = on_select_view
        self.on_checkout_branch = on_checkout_branch
        self.on_checkout_remote_branch = on_checkout_remote_branch
        self.on_delete_branch = on_delete_branch
        self.on_pop_stash = on_pop_stash
        self.on_drop_stash = on_drop_stash
        self.on_open_submodule = on_open_submodule
        self.on_init_submodule = on_init_submodule
        self.tag = tag

        self.file_status_label_tag = "sb_status_label"
        self.history_label_tag = "sb_history_label"
        self.submodules_label_tag = "sb_submodules_label"
        self.branches_tree_tag = "sb_branches_tree"
        self.remotes_tree_tag = "sb_remotes_tree"
        self.submodules_tree_tag = "sb_submodules_tree"
        self.stashes_tree_tag = "sb_stashes_tree"
        self.tags_tree_tag = "sb_tags_tree"

        self._danger_theme: Optional[str] = None
        self._primary_theme: Optional[str] = None

        # Track item IDs for geometry verification / testing
        self.branch_row_items: dict[str, tuple[int, Optional[int]]] = {}
        self.submodule_button_items: dict[str, int] = {}

    def build(self) -> None:
        """Construct the sidebar tree views."""
        self._danger_theme = create_danger_button_theme()
        self._primary_theme = create_primary_button_theme()

        with dpg.child_window(
            parent=self.parent_tag,
            tag=self.tag,
            width=self.SIDEBAR_WIDTH,
            border=True,
        ):
            # 1. WORKSPACE
            with dpg.tree_node(label="WORKSPACE", default_open=True):
                dpg.add_selectable(
                    label="File Status",
                    tag=self.file_status_label_tag,
                    default_value=True,
                    callback=lambda: self._select_view("status"),
                )
                dpg.add_selectable(
                    label="History",
                    tag=self.history_label_tag,
                    callback=lambda: self._select_view("history"),
                )
                dpg.add_selectable(
                    label="Submodules",
                    tag=self.submodules_label_tag,
                    callback=lambda: self._select_view("submodules"),
                )

            dpg.add_spacer(height=4)

            # 2. BRANCHES
            with dpg.tree_node(label="BRANCHES", tag=self.branches_tree_tag, default_open=True):
                dpg.add_text("No branches", color=SourceTreeColors.TEXT_MUTED)

            dpg.add_spacer(height=4)

            # 3. REMOTES
            with dpg.tree_node(label="REMOTES", tag=self.remotes_tree_tag, default_open=True):
                dpg.add_text("No remotes", color=SourceTreeColors.TEXT_MUTED)

            dpg.add_spacer(height=4)

            # 4. SUBMODULES
            with dpg.tree_node(label="SUBMODULES", tag=self.submodules_tree_tag, default_open=True):
                dpg.add_text("No submodules", color=SourceTreeColors.TEXT_MUTED)

            dpg.add_spacer(height=4)

            # 5. STASHES
            with dpg.tree_node(label="STASHES", tag=self.stashes_tree_tag, default_open=False):
                dpg.add_text("No stashes", color=SourceTreeColors.TEXT_MUTED)

            dpg.add_spacer(height=4)

            # 6. TAGS
            with dpg.tree_node(label="TAGS", tag=self.tags_tree_tag, default_open=False):
                dpg.add_text("No tags", color=SourceTreeColors.TEXT_MUTED)

    def _select_view(self, view_name: str) -> None:
        if dpg.does_item_exist(self.file_status_label_tag):
            dpg.set_value(self.file_status_label_tag, view_name == "status")
        if dpg.does_item_exist(self.history_label_tag):
            dpg.set_value(self.history_label_tag, view_name == "history")
        if dpg.does_item_exist(self.submodules_label_tag):
            dpg.set_value(self.submodules_label_tag, view_name == "submodules")
        self.on_select_view(view_name)

    def select_view_externally(self, view_name: str) -> None:
        self._select_view(view_name)

    @staticmethod
    def _truncate_label(text: str, max_len: int) -> str:
        if len(text) <= max_len:
            return text
        return text[: max_len - 2] + ".."

    def _handle_remote_branch_click(self, branch: BranchInfo) -> None:
        if self.on_checkout_remote_branch is not None:
            self.on_checkout_remote_branch(branch)
        else:
            self.on_checkout_branch(branch.name)

    def update_data(
        self,
        status: RepoStatus,
        branches: List[BranchInfo],
        stashes: List[StashInfo],
        tags: List[TagInfo],
        commit_count: int = 0,
        submodules: Optional[List[SubmoduleInfo]] = None,
    ) -> None:
        """Refresh sidebar tree contents."""
        submodules = submodules or []

        # 1. Update Workspace counts
        uncommitted_count = len(status.files)
        status_label = f"File Status ({uncommitted_count})" if uncommitted_count > 0 else "File Status"
        dpg.configure_item(self.file_status_label_tag, label=status_label)

        history_label = f"History ({commit_count})" if commit_count > 0 else "History"
        dpg.configure_item(self.history_label_tag, label=history_label)

        submodules_label = f"Submodules ({len(submodules)})" if submodules else "Submodules"
        if dpg.does_item_exist(self.submodules_label_tag):
            dpg.configure_item(self.submodules_label_tag, label=submodules_label)

        # 2. Update Local Branches
        dpg.delete_item(self.branches_tree_tag, children_only=True)
        self.branch_row_items.clear()
        local_branches = [b for b in branches if not b.is_remote]
        if not local_branches:
            dpg.add_text("No local branches", parent=self.branches_tree_tag, color=SourceTreeColors.TEXT_MUTED)
        else:
            for b in local_branches:
                prefix = "* " if b.is_current else "  "
                max_chars = 24 if b.is_current else 19
                display_name = self._truncate_label(b.name, max_chars)
                label = f"{prefix}{display_name}"
                sel_width = self.CURRENT_BRANCH_SELECTABLE_WIDTH if b.is_current else self.BRANCH_SELECTABLE_WIDTH

                item_group = dpg.add_group(parent=self.branches_tree_tag, horizontal=True)
                sel_id = dpg.add_selectable(
                    parent=item_group,
                    label=label,
                    width=sel_width,
                    default_value=b.is_current,
                    user_data=b.name,
                    callback=lambda s, a, u: self.on_checkout_branch(u),
                )
                with dpg.tooltip(sel_id):
                    tip = f"Branch: {b.name}"
                    if b.tracking_branch:
                        tip += f"\nTracks: {b.tracking_branch}"
                    dpg.add_text(tip)

                del_btn_id: Optional[int] = None
                if not b.is_current:
                    del_btn_id = dpg.add_button(
                        parent=item_group,
                        label="Del",
                        width=self.DELETE_BTN_WIDTH,
                        user_data=b.name,
                        callback=lambda s, a, u: self.on_delete_branch(u),
                    )
                    if self._danger_theme:
                        dpg.bind_item_theme(del_btn_id, self._danger_theme)
                    with dpg.tooltip(del_btn_id):
                        dpg.add_text(f"Delete local branch '{b.name}'")

                self.branch_row_items[b.name] = (sel_id, del_btn_id)

        # 3. Update Remotes
        dpg.delete_item(self.remotes_tree_tag, children_only=True)
        remote_branches = [b for b in branches if b.is_remote]
        if not remote_branches:
            dpg.add_text("No remotes configured", parent=self.remotes_tree_tag, color=SourceTreeColors.TEXT_MUTED)
        else:
            remotes_map: dict[str, list[BranchInfo]] = {}
            for b in remote_branches:
                r_name = b.remote_name or "remotes"
                remotes_map.setdefault(r_name, []).append(b)

            for r_name, r_branches in remotes_map.items():
                with dpg.tree_node(parent=self.remotes_tree_tag, label=r_name, default_open=True):
                    for b in r_branches:
                        remote_sel = dpg.add_selectable(
                            label=f"  {self._truncate_label(b.short_name, 24)}",
                            user_data=b,
                            callback=lambda s, a, u: self._handle_remote_branch_click(u),
                        )
                        with dpg.tooltip(remote_sel):
                            dpg.add_text(f"Checkout '{b.short_name}' tracking '{b.name}'")

        # 4. Update Submodules Tree
        dpg.delete_item(self.submodules_tree_tag, children_only=True)
        self.submodule_button_items.clear()
        if not submodules:
            dpg.add_text("No submodules", parent=self.submodules_tree_tag, color=SourceTreeColors.TEXT_MUTED)
        else:
            tree_roots = build_submodule_tree(submodules)
            for node in tree_roots:
                self._render_submodule_tree_node(parent=self.submodules_tree_tag, node=node)

        # 5. Update Stashes
        dpg.delete_item(self.stashes_tree_tag, children_only=True)
        if not stashes:
            dpg.add_text("No stashes", parent=self.stashes_tree_tag, color=SourceTreeColors.TEXT_MUTED)
        else:
            for s in stashes:
                stash_group = dpg.add_group(parent=self.stashes_tree_tag, horizontal=True)
                dpg.add_text(f"{s.id}: {s.message[:18]}", parent=stash_group)
                dpg.add_button(
                    parent=stash_group,
                    label="Pop",
                    user_data=s.id,
                    callback=lambda s_btn, a, u: self.on_pop_stash(u),
                )
                dpg.add_button(
                    parent=stash_group,
                    label="Del",
                    user_data=s.id,
                    callback=lambda s_btn, a, u: self.on_drop_stash(u),
                )

        # 6. Update Tags
        dpg.delete_item(self.tags_tree_tag, children_only=True)
        if not tags:
            dpg.add_text("No tags", parent=self.tags_tree_tag, color=SourceTreeColors.TEXT_MUTED)
        else:
            for t in tags:
                dpg.add_text(f"● {t.name}", parent=self.tags_tree_tag, color=SourceTreeColors.PRIMARY_HOVER)

    def _render_submodule_tree_node(self, parent: int | str, node: SubmoduleTreeNode) -> None:
        if not node.is_submodule:
            with dpg.tree_node(parent=parent, label=f"{node.label}/", default_open=True) as dir_node:
                for child in node.children:
                    self._render_submodule_tree_node(parent=dir_node, node=child)
            return

        sub = node.submodule
        assert sub is not None
        status_color = self._get_submodule_color(sub)

        row_group = dpg.add_group(parent=parent, horizontal=True)
        if sub.is_initialized:
            btn_id = dpg.add_button(
                parent=row_group,
                label="Open",
                width=self.SUBMODULE_BTN_WIDTH,
                user_data=sub,
                callback=lambda s, a, u: self.on_open_submodule(u) if self.on_open_submodule else None,
            )
            if self._primary_theme:
                dpg.bind_item_theme(btn_id, self._primary_theme)
            with dpg.tooltip(btn_id):
                dpg.add_text(f"Open submodule '{sub.path}' as repository")
        else:
            btn_id = dpg.add_button(
                parent=row_group,
                label="Init",
                width=self.SUBMODULE_BTN_WIDTH,
                user_data=sub,
                callback=lambda s, a, u: self.on_init_submodule(u) if self.on_init_submodule else None,
            )
            with dpg.tooltip(btn_id):
                dpg.add_text(f"Initialize submodule '{sub.path}'")

        self.submodule_button_items[sub.path] = btn_id

        name_txt = dpg.add_text(
            self._truncate_label(node.label, 18),
            parent=row_group,
            color=status_color,
        )
        with dpg.tooltip(name_txt):
            tip = f"Submodule: {sub.path}\nStatus: {sub.status_label}"
            if sub.short_hash:
                tip += f"\nCommit: {sub.short_hash}"
            if sub.describe:
                tip += f" ({sub.describe})"
            dpg.add_text(tip)

        if node.children:
            with dpg.tree_node(parent=parent, label=f"{node.label} (nested)", default_open=True) as nested_node:
                for child in node.children:
                    self._render_submodule_tree_node(parent=nested_node, node=child)

    @staticmethod
    def _get_submodule_color(sub: SubmoduleInfo) -> tuple:
        if sub.is_conflict:
            return SourceTreeColors.STATUS_CONFLICT
        if sub.is_dirty:
            return SourceTreeColors.STATUS_MODIFIED
        if not sub.is_initialized:
            return SourceTreeColors.TEXT_MUTED
        return SourceTreeColors.TEXT_NORMAL
