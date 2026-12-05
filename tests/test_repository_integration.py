"""End-to-end integration tests using an isolated temporary Git repository."""

import os
import shutil
import subprocess
import tempfile
import pytest
from clankit.git.repository import GitRepository


@pytest.fixture
def temp_repo():
    tmp_dir = tempfile.mkdtemp(prefix="clankit_test_repo_")
    # Initialize real git repository
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_dir, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_dir, check=True)

    # Initial commit
    file1 = os.path.join(tmp_dir, "file1.txt")
    with open(file1, "w") as f:
        f.write("Line 1\nLine 2\n")
    subprocess.run(["git", "add", "file1.txt"], cwd=tmp_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=tmp_dir, check=True)

    repo = GitRepository(tmp_dir)
    yield repo, tmp_dir

    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_integration_status_and_staging(temp_repo):
    repo, tmp_dir = temp_repo
    assert repo.is_valid() is True

    # 1. Modify file1.txt
    file1 = os.path.join(tmp_dir, "file1.txt")
    with open(file1, "a") as f:
        f.write("Line 3 modified\n")

    # 2. Add an untracked file
    file2 = os.path.join(tmp_dir, "untracked.py")
    with open(file2, "w") as f:
        f.write("print('hello')\n")

    status = repo.get_status()
    assert len(status.unstaged_files) == 2
    assert len(status.staged_files) == 0

    # 3. Stage file1.txt
    repo.stage_file("file1.txt")
    status = repo.get_status()
    assert len(status.staged_files) == 1
    assert status.staged_files[0].path == "file1.txt"

    # 4. Check diff
    diff_staged = repo.get_diff("file1.txt", staged=True)
    assert "+Line 3 modified" in diff_staged

    # 5. Unstage file1.txt
    repo.unstage_file("file1.txt")
    status = repo.get_status()
    assert len(status.staged_files) == 0
    assert len(status.unstaged_files) == 2


def test_integration_commit_and_branches(temp_repo):
    repo, tmp_dir = temp_repo

    # Stage all and commit
    file2 = os.path.join(tmp_dir, "feature.txt")
    with open(file2, "w") as f:
        f.write("feature code\n")

    repo.stage_all()
    res = repo.commit("Add feature", body="Detailed description of feature")
    assert res.success is True

    # Check commit log
    commits = repo.get_log(max_count=10)
    assert len(commits) == 2
    assert commits[0].subject == "Add feature"
    assert commits[0].body == "Detailed description of feature"

    # Create and checkout a branch
    res = repo.checkout_branch("feature/test-branch", create=True)
    assert res.success is True

    branches = repo.get_branches()
    branch_names = [b.name for b in branches]
    assert "feature/test-branch" in branch_names
    current = next(b for b in branches if b.is_current)
    assert current.name == "feature/test-branch"


def test_integration_stash(temp_repo):
    repo, tmp_dir = temp_repo

    file1 = os.path.join(tmp_dir, "file1.txt")
    with open(file1, "a") as f:
        f.write("Temporary uncommitted line\n")

    # Save stash
    res = repo.stash_save("WIP test stash")
    assert res.success is True

    stashes = repo.get_stashes()
    assert len(stashes) == 1
    assert "WIP test stash" in stashes[0].message

    # Pop stash
    res = repo.stash_pop()
    assert res.success is True

    stashes_after = repo.get_stashes()
    assert len(stashes_after) == 0


def test_integration_checkout_remote_branch_tracks_remote():
    base_dir = tempfile.mkdtemp(prefix="clankit_remote_test_")
    try:
        bare_remote = os.path.join(base_dir, "remote.git")
        seed_repo = os.path.join(base_dir, "seed")
        clone_repo = os.path.join(base_dir, "clone")

        subprocess.run(["git", "init", "--bare", bare_remote], check=True, capture_output=True)
        subprocess.run(["git", "init", "-b", "main", seed_repo], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Seed User"], cwd=seed_repo, check=True)
        subprocess.run(["git", "config", "user.email", "seed@example.com"], cwd=seed_repo, check=True)
        with open(os.path.join(seed_repo, "README.md"), "w") as f:
            f.write("hello\n")
        subprocess.run(["git", "add", "."], cwd=seed_repo, check=True)
        subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=seed_repo, check=True, capture_output=True)
        subprocess.run(["git", "remote", "add", "origin", bare_remote], cwd=seed_repo, check=True)
        subprocess.run(["git", "push", "-u", "origin", "main"], cwd=seed_repo, check=True, capture_output=True)

        # Create a feature branch on the remote
        subprocess.run(["git", "checkout", "-b", "feature/remote-work"], cwd=seed_repo, check=True, capture_output=True)
        with open(os.path.join(seed_repo, "feat.txt"), "w") as f:
            f.write("remote feature\n")
        subprocess.run(["git", "add", "."], cwd=seed_repo, check=True)
        subprocess.run(["git", "commit", "-m", "Remote feature commit"], cwd=seed_repo, check=True, capture_output=True)
        subprocess.run(["git", "push", "-u", "origin", "feature/remote-work"], cwd=seed_repo, check=True, capture_output=True)

        # Clone into working repo (only local 'main' exists initially)
        subprocess.run(["git", "clone", bare_remote, clone_repo], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Clone User"], cwd=clone_repo, check=True)
        subprocess.run(["git", "config", "user.email", "clone@example.com"], cwd=clone_repo, check=True)

        repo = GitRepository(clone_repo)
        assert not repo.local_branch_exists("feature/remote-work")

        # Checkout remote branch -> should create local tracking branch, NOT detached HEAD
        res = repo.checkout_remote_branch("origin/feature/remote-work")
        assert res.success is True

        status = repo.get_status()
        assert status.is_detached is False
        assert status.current_branch == "feature/remote-work"
        assert status.upstream == "origin/feature/remote-work"

        # Commit a new change and verify it can be pushed back to the remote cleanly
        with open(os.path.join(clone_repo, "feat.txt"), "a") as f:
            f.write("local commit on tracking branch\n")
        repo.stage_all()
        commit_res = repo.commit("Local work on tracked branch")
        assert commit_res.success is True

        push_res = repo.runner.run(["push"], cwd=repo.root)
        assert push_res.success is True

        # Switch back to main, then checkout the remote branch again -> switches to existing local tracking branch
        assert repo.checkout_branch("main").success is True
        res_again = repo.checkout_remote_branch("origin/feature/remote-work")
        assert res_again.success is True
        status_again = repo.get_status()
        assert status_again.is_detached is False
        assert status_again.current_branch == "feature/remote-work"
    finally:
        shutil.rmtree(base_dir, ignore_errors=True)


def test_integration_delete_branch_merged_and_unmerged(temp_repo):
    repo, tmp_dir = temp_repo

    # Create a merged branch whose name sorts alphabetically BEFORE 'main'
    assert repo.checkout_branch("alpha-merged", create=True).success is True
    assert repo.checkout_branch("main").success is True

    # Create an unmerged branch with a commit
    assert repo.checkout_branch("beta-unmerged", create=True).success is True
    with open(os.path.join(tmp_dir, "wip.txt"), "w") as f:
        f.write("unmerged work\n")
    repo.stage_all()
    assert repo.commit("Unmerged commit").success is True
    assert repo.checkout_branch("main").success is True

    names = [b.name for b in repo.get_branches()]
    assert "alpha-merged" in names
    assert "beta-unmerged" in names

    # Delete merged branch with standard -d
    assert repo.delete_branch("alpha-merged", force=False).success is True
    assert "alpha-merged" not in [b.name for b in repo.get_branches()]

    # Standard -d refuses unmerged branch, force -D deletes it
    fail_res = repo.delete_branch("beta-unmerged", force=False)
    assert fail_res.success is False
    assert "not fully merged" in fail_res.stderr.lower()

    assert repo.delete_branch("beta-unmerged", force=True).success is True
    assert "beta-unmerged" not in [b.name for b in repo.get_branches()]


def test_integration_submodules_nested_and_superproject():
    base_dir = tempfile.mkdtemp(prefix="clankit_submod_test_")
    try:
        sub_b_src = os.path.join(base_dir, "sub_b_src")
        sub_a_src = os.path.join(base_dir, "sub_a_src")
        parent_dir = os.path.join(base_dir, "parent")

        # 1. Create leaf submodule source repo (sub_b)
        subprocess.run(["git", "init", "-b", "main", sub_b_src], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=sub_b_src, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=sub_b_src, check=True)
        with open(os.path.join(sub_b_src, "b.txt"), "w") as f:
            f.write("sub b\n")
        subprocess.run(["git", "add", "."], cwd=sub_b_src, check=True)
        subprocess.run(["git", "commit", "-m", "Sub B initial"], cwd=sub_b_src, check=True, capture_output=True)

        # 2. Create mid-level submodule source repo (sub_a) containing nested sub_b
        subprocess.run(["git", "init", "-b", "main", sub_a_src], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=sub_a_src, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=sub_a_src, check=True)
        with open(os.path.join(sub_a_src, "a.txt"), "w") as f:
            f.write("sub a\n")
        subprocess.run(["git", "add", "."], cwd=sub_a_src, check=True)
        subprocess.run(["git", "commit", "-m", "Sub A initial"], cwd=sub_a_src, check=True, capture_output=True)
        subprocess.run(
            ["git", "-c", "protocol.file.allow=always", "submodule", "add", sub_b_src, "deps/sub_b"],
            cwd=sub_a_src,
            check=True,
            capture_output=True,
        )
        subprocess.run(["git", "commit", "-m", "Add nested sub_b"], cwd=sub_a_src, check=True, capture_output=True)

        # 3. Create parent repo containing libs/sub_a
        subprocess.run(["git", "init", "-b", "main", parent_dir], check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=parent_dir, check=True)
        subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=parent_dir, check=True)
        with open(os.path.join(parent_dir, "root.txt"), "w") as f:
            f.write("root\n")
        subprocess.run(["git", "add", "."], cwd=parent_dir, check=True)
        subprocess.run(["git", "commit", "-m", "Root initial"], cwd=parent_dir, check=True, capture_output=True)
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

        parent_repo = GitRepository(parent_dir)
        assert parent_repo.get_superproject_root() is None

        subs = parent_repo.get_submodules()
        assert len(subs) == 2
        by_path = {s.path: s for s in subs}
        assert "libs/sub_a" in by_path
        assert "libs/sub_a/deps/sub_b" in by_path
        assert by_path["libs/sub_a"].is_initialized is True
        assert by_path["libs/sub_a/deps/sub_b"].parent_path == "libs/sub_a"

        # Verify superproject navigation from sub_a and sub_b
        sub_a_repo = GitRepository(by_path["libs/sub_a"].abs_path)
        assert sub_a_repo.is_valid() is True
        assert os.path.realpath(sub_a_repo.get_superproject_root()) == os.path.realpath(parent_repo.root)

        sub_b_repo = GitRepository(by_path["libs/sub_a/deps/sub_b"].abs_path)
        assert sub_b_repo.is_valid() is True
        assert os.path.realpath(sub_b_repo.get_superproject_root()) == os.path.realpath(sub_a_repo.root)
    finally:
        shutil.rmtree(base_dir, ignore_errors=True)
