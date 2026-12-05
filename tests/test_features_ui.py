"""End-to-end UI tests for remote branch tracking checkout, branch delete button layout/action, and submodule tree.

Note: Dear PyGui's GLFW backend keeps process-global window callbacks on Linux/X11 that can
segfault if multiple viewports are created and destroyed sequentially in the same process.
Each viewport test therefore executes in a clean isolated Python subprocess.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import dearpygui.dearpygui as dpg
from clankit.ui.app import ClankitApp


def _run_isolated(fn_name: str) -> None:
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    res = subprocess.run(
        [sys.executable, "-c", f"from tests.test_features_ui import {fn_name}; {fn_name}()"],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, (
        f"Isolated UI test '{fn_name}' failed (exit {res.returncode}):\n"
        f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    )


def _impl_remote_branch_click_creates_tracking_branch() -> None:
    base_dir = tempfile.mkdtemp(prefix="clankit_ui_remote_")
    try:
        bare_remote = os.path.join(base_dir, "remote.git")
        seed_repo = os.path.join(base_dir, "seed")
        clone_repo = os.path.join(base_dir, "clone")

        subprocess.run(["git", "init", "--bare", bare_remote], check=True, capture_output=True)
        subprocess.run(["git", "init", "-b", "main", seed_repo], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Seed"], cwd=seed_repo, check=True)
        subprocess.run(["git", "config", "user.email", "seed@example.com"], cwd=seed_repo, check=True)
        with open(os.path.join(seed_repo, "README.md"), "w") as f:
            f.write("hello\n")
        subprocess.run(["git", "add", "."], cwd=seed_repo, check=True)
        subprocess.run(["git", "commit", "-m", "Initial"], cwd=seed_repo, check=True, capture_output=True)
        subprocess.run(["git", "remote", "add", "origin", bare_remote], cwd=seed_repo, check=True)
        subprocess.run(["git", "push", "-u", "origin", "main"], cwd=seed_repo, check=True, capture_output=True)

        subprocess.run(["git", "checkout", "-b", "feature/ui-track"], cwd=seed_repo, check=True, capture_output=True)
        with open(os.path.join(seed_repo, "ui.txt"), "w") as f:
            f.write("ui feature\n")
        subprocess.run(["git", "add", "."], cwd=seed_repo, check=True)
        subprocess.run(["git", "commit", "-m", "UI feature"], cwd=seed_repo, check=True, capture_output=True)
        subprocess.run(["git", "push", "-u", "origin", "feature/ui-track"], cwd=seed_repo, check=True, capture_output=True)

        subprocess.run(["git", "clone", bare_remote, clone_repo], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Clone"], cwd=clone_repo, check=True)
        subprocess.run(["git", "config", "user.email", "clone@example.com"], cwd=clone_repo, check=True)

        app = ClankitApp(initial_path=clone_repo)
        app.build_ui()
        try:
            dpg.show_viewport()
            app.refresh()
            dpg.render_dearpygui_frame()

            branches = app.repo.get_branches()
            remote_branch = next(b for b in branches if b.is_remote and b.short_name == "feature/ui-track")

            # Simulate clicking the remote branch in the sidebar
            app.sidebar._handle_remote_branch_click(remote_branch)
            dpg.render_dearpygui_frame()

            status = app.repo.get_status()
            assert status.is_detached is False
            assert status.current_branch == "feature/ui-track"
            assert status.upstream == "origin/feature/ui-track"
        finally:
            dpg.stop_dearpygui()
            dpg.destroy_context()
    finally:
        shutil.rmtree(base_dir, ignore_errors=True)


def _impl_delete_branch_button_geometry_and_execution() -> None:
    tmp_dir = tempfile.mkdtemp(prefix="clankit_ui_del_branch_")
    try:
        subprocess.run(["git", "init", "-b", "main"], cwd=tmp_dir, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_dir, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_dir, check=True)
        with open(os.path.join(tmp_dir, "a.txt"), "w") as f:
            f.write("initial\n")
        subprocess.run(["git", "add", "."], cwd=tmp_dir, check=True)
        subprocess.run(["git", "commit", "-m", "Initial"], cwd=tmp_dir, check=True, capture_output=True)

        # Create a merged branch sorting alphabetically before 'main' and an unmerged branch
        subprocess.run(["git", "branch", "alpha/very-long-merged-branch-name"], cwd=tmp_dir, check=True)
        subprocess.run(["git", "checkout", "-b", "beta-unmerged"], cwd=tmp_dir, check=True, capture_output=True)
        with open(os.path.join(tmp_dir, "b.txt"), "w") as f:
            f.write("unmerged\n")
        subprocess.run(["git", "add", "."], cwd=tmp_dir, check=True)
        subprocess.run(["git", "commit", "-m", "Unmerged"], cwd=tmp_dir, check=True, capture_output=True)
        subprocess.run(["git", "checkout", "main"], cwd=tmp_dir, check=True, capture_output=True)

        app = ClankitApp(initial_path=tmp_dir)
        app.build_ui()
        try:
            dpg.show_viewport()
            app.refresh()
            for _ in range(3):
                dpg.render_dearpygui_frame()

            # Verify zero overlap and full visibility of delete buttons in the sidebar
            sb_pos = dpg.get_item_pos(app.sidebar.tag)
            sb_size = dpg.get_item_rect_size(app.sidebar.tag)
            sb_right = sb_pos[0] + sb_size[0]

            assert "alpha/very-long-merged-branch-name" in app.sidebar.branch_row_items
            assert "beta-unmerged" in app.sidebar.branch_row_items

            for bname in ("alpha/very-long-merged-branch-name", "beta-unmerged"):
                sel_id, del_id = app.sidebar.branch_row_items[bname]
                assert del_id is not None
                s_max = dpg.get_item_rect_max(sel_id)
                d_min = dpg.get_item_rect_min(del_id)
                d_max = dpg.get_item_rect_max(del_id)
                assert s_max[0] <= d_min[0], f"Selectable overlaps delete button for {bname}"
                assert d_max[0] <= sb_right - 4, f"Delete button clipped for {bname}"
                assert (d_max[0] - d_min[0]) >= 30
                assert (d_max[1] - d_min[1]) >= 18

            # Delete merged branch via delete confirmation modal
            app._action_delete_branch("alpha/very-long-merged-branch-name")
            dpg.render_dearpygui_frame()
            assert dpg.does_item_exist("modal_delete_branch_confirm")
            children = dpg.get_item_children("modal_delete_branch_confirm", 1)
            force_cb = next(c for c in children if dpg.get_item_type(c) == "mvAppItemType::mvCheckbox")
            assert dpg.get_value(force_cb) is False

            btn_group = next(c for c in children if dpg.get_item_type(c) == "mvAppItemType::mvGroup")
            delete_btn = dpg.get_item_children(btn_group, 1)[0]
            dpg.get_item_configuration(delete_btn)["callback"]()
            dpg.render_dearpygui_frame()

            assert not app.repo.local_branch_exists("alpha/very-long-merged-branch-name")
            assert "alpha/very-long-merged-branch-name" not in app.sidebar.branch_row_items

            # Delete unmerged branch: first confirm with force=False -> re-prompts with force=True -> second confirm deletes it
            app._action_delete_branch("beta-unmerged")
            dpg.render_dearpygui_frame()
            children = dpg.get_item_children("modal_delete_branch_confirm", 1)
            btn_group = next(c for c in children if dpg.get_item_type(c) == "mvAppItemType::mvGroup")
            delete_btn = dpg.get_item_children(btn_group, 1)[0]
            dpg.get_item_configuration(delete_btn)["callback"]()
            dpg.render_dearpygui_frame()

            assert app.repo.local_branch_exists("beta-unmerged")
            assert dpg.does_item_exist("modal_delete_branch_confirm")
            children2 = dpg.get_item_children("modal_delete_branch_confirm", 1)
            force_cb2 = next(c for c in children2 if dpg.get_item_type(c) == "mvAppItemType::mvCheckbox")
            assert dpg.get_value(force_cb2) is True

            btn_group2 = next(c for c in children2 if dpg.get_item_type(c) == "mvAppItemType::mvGroup")
            delete_btn2 = dpg.get_item_children(btn_group2, 1)[0]
            dpg.get_item_configuration(delete_btn2)["callback"]()
            dpg.render_dearpygui_frame()

            assert not app.repo.local_branch_exists("beta-unmerged")
            assert "beta-unmerged" not in app.sidebar.branch_row_items
        finally:
            dpg.stop_dearpygui()
            dpg.destroy_context()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _impl_submodule_tree_and_open_in_same_window() -> None:
    base_dir = tempfile.mkdtemp(prefix="clankit_ui_submod_")
    try:
        sub_b_src = os.path.join(base_dir, "sub_b_src")
        sub_a_src = os.path.join(base_dir, "sub_a_src")
        parent_dir = os.path.join(base_dir, "parent")

        subprocess.run(["git", "init", "-b", "main", sub_b_src], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=sub_b_src, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=sub_b_src, check=True)
        with open(os.path.join(sub_b_src, "b.txt"), "w") as f:
            f.write("sub b\n")
        subprocess.run(["git", "add", "."], cwd=sub_b_src, check=True)
        subprocess.run(["git", "commit", "-m", "Sub B commit"], cwd=sub_b_src, check=True, capture_output=True)

        subprocess.run(["git", "init", "-b", "main", sub_a_src], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=sub_a_src, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=sub_a_src, check=True)
        with open(os.path.join(sub_a_src, "a.txt"), "w") as f:
            f.write("sub a\n")
        subprocess.run(["git", "add", "."], cwd=sub_a_src, check=True)
        subprocess.run(["git", "commit", "-m", "Sub A commit"], cwd=sub_a_src, check=True, capture_output=True)
        subprocess.run(
            ["git", "-c", "protocol.file.allow=always", "submodule", "add", sub_b_src, "deps/sub_b"],
            cwd=sub_a_src,
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "commit", "-m", "Add nested sub_b"], cwd=sub_a_src, check=True, capture_output=True)

        subprocess.run(["git", "init", "-b", "main", parent_dir], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=parent_dir, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=parent_dir, check=True)
        with open(os.path.join(parent_dir, "root.txt"), "w") as f:
            f.write("root\n")
        subprocess.run(["git", "add", "."], cwd=parent_dir, check=True)
        subprocess.run(["git", "commit", "-m", "Root commit"], cwd=parent_dir, check=True, capture_output=True)
        subprocess.run(
            ["git", "-c", "protocol.file.allow=always", "submodule", "add", sub_a_src, "libs/sub_a"],
            cwd=parent_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "-c", "protocol.file.allow=always", "submodule", "update", "--init", "--recursive"],
            cwd=parent_dir,
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "commit", "-m", "Add sub_a"], cwd=parent_dir, check=True, capture_output=True)

        app = ClankitApp(initial_path=parent_dir)
        app.build_ui()
        try:
            dpg.show_viewport()
            app.refresh()

            # Switch to Submodules view and render
            app._switch_view("submodules")
            for _ in range(3):
                dpg.render_dearpygui_frame()

            assert dpg.is_item_shown(app.submodules_view.tag)
            assert not dpg.is_item_shown(app.toolbar.parent_repo_btn_tag)
            assert "libs/sub_a" in app.sidebar.submodule_button_items
            assert "libs/sub_a/deps/sub_b" in app.sidebar.submodule_button_items
            assert len(app.submodules_view.submodules) == 2

            # Open libs/sub_a directly in the same Clankit window
            sub_a = next(s for s in app.submodules if s.path == "libs/sub_a")
            app._action_open_submodule(sub_a)
            dpg.render_dearpygui_frame()

            assert os.path.realpath(app.repo.root) == os.path.realpath(sub_a.abs_path)
            assert os.path.realpath(app.superproject_root) == os.path.realpath(parent_dir)
            assert dpg.is_item_shown(app.toolbar.parent_repo_btn_tag)
            assert len(app.submodules) == 1
            assert app.submodules[0].path == "deps/sub_b"

            # Open nested deps/sub_b in the same Clankit window
            sub_b = app.submodules[0]
            app._action_open_submodule(sub_b)
            dpg.render_dearpygui_frame()

            assert os.path.realpath(app.repo.root) == os.path.realpath(sub_b.abs_path)
            assert os.path.realpath(app.superproject_root) == os.path.realpath(sub_a.abs_path)
            assert dpg.is_item_shown(app.toolbar.parent_repo_btn_tag)

            # Navigate back up to sub_a, then back up to parent_dir
            app._action_open_parent_repo()
            dpg.render_dearpygui_frame()
            assert os.path.realpath(app.repo.root) == os.path.realpath(sub_a.abs_path)

            app._action_open_parent_repo()
            dpg.render_dearpygui_frame()
            assert os.path.realpath(app.repo.root) == os.path.realpath(parent_dir)
            assert app.superproject_root is None
            assert not dpg.is_item_shown(app.toolbar.parent_repo_btn_tag)
        finally:
            dpg.stop_dearpygui()
            dpg.destroy_context()
    finally:
        shutil.rmtree(base_dir, ignore_errors=True)


def test_ui_remote_branch_click_creates_tracking_branch():
    _run_isolated("_impl_remote_branch_click_creates_tracking_branch")


def test_ui_delete_branch_button_geometry_and_execution():
    _run_isolated("_impl_delete_branch_button_geometry_and_execution")


def test_ui_submodule_tree_and_open_in_same_window():
    _run_isolated("_impl_submodule_tree_and_open_in_same_window")
