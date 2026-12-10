"""Tests for oc, run against the fake opencode in tests/bin. `pytest tests`."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
OC = HERE.parent / "skills" / "model-panel" / "scripts" / "oc"


@pytest.fixture
def env(tmp_path):
    e = dict(os.environ)
    e["PATH"] = f"{HERE / 'bin'}{os.pathsep}{e['PATH']}"
    e["TMPDIR"] = str(tmp_path / "tmp")
    e["OC_FAKE_PIDS"] = str(tmp_path / "pids")
    (tmp_path / "tmp").mkdir()
    for k in ("GIT_DIR", "GIT_WORK_TREE"):
        e.pop(k, None)
    return e


def oc(env, *args, cwd=None, timeout=60):
    return subprocess.run([sys.executable, str(OC), *args], env=env, cwd=cwd, capture_output=True,
                          text=True, timeout=timeout)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q")
    (r / "a.txt").write_text("a\n")
    (r / "design.md").write_text("committed text\n")
    git(r, "add", ".")
    git(r, "commit", "-qm", "init")
    return r


# ask

def test_ask_prints_the_answer(env):
    r = oc(env, "ask", "reviewer", "-m", "good", "--", "hi")
    assert r.returncode == 0
    assert r.stdout.startswith("answer from good")
    assert "[oc] ask reviewer good" in r.stderr


def test_ask_without_dir_removes_its_empty_folder(env, tmp_path):
    r = oc(env, "ask", "reviewer", "-m", "good", "--", "hi")
    folder = r.stdout.split(" in ", 1)[1].strip()
    assert Path(folder).name.startswith("oc-empty-")
    assert not Path(folder).exists()
    assert list((tmp_path / "tmp").iterdir()) == []


def test_incomplete_run_is_flagged(env):
    r = oc(env, "ask", "reviewer", "-m", "cut", "--", "hi")
    assert r.returncode == 1
    assert r.stdout.startswith("[oc] INCOMPLETE")
    assert "half an answer" in r.stdout


def test_error_event_is_incomplete(env):
    r = oc(env, "ask", "reviewer", "-m", "bad", "--", "hi")
    assert r.returncode == 1
    assert "error event" in r.stderr


def test_killed_by_a_signal_exits_128_plus_n(env):
    r = oc(env, "ask", "reviewer", "-m", "die", "--", "hi")
    assert r.returncode == 128 + signal.SIGKILL


def test_missing_attachment_is_a_clear_error(env, tmp_path):
    r = oc(env, "ask", "reviewer", "-m", "good", "-f", "missing.txt", "--", "hi", cwd=tmp_path)
    assert r.returncode == 1
    assert "-f missing.txt: not a file" in r.stderr
    assert "Traceback" not in r.stderr


def test_judge_in_a_panel_folder_is_warned(env, tmp_path):
    out = tmp_path / "out"
    oc(env, "panel", "reviewer", "-m", "m1,m2", "-o", str(out), "--blind", "--", "hi")
    r = oc(env, "ask", "judge", "-m", "j", "-d", str(out), "--", "rank")
    assert "key.json" in r.stderr and "fresh folder" in r.stderr
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    (fresh / "A.md").write_text((out / "A.md").read_text())
    r = oc(env, "ask", "judge", "-m", "j", "-d", str(fresh), "--", "rank")
    assert "WARNING" not in r.stderr


# panel

def test_panel_writes_answers_and_summary(env, tmp_path):
    out = tmp_path / "out"
    r = oc(env, "panel", "reviewer", "-m", "m1,acme/m2", "-o", str(out), "--", "hi")
    assert r.returncode == 0
    assert (out / "m1.md").read_text().startswith("answer from m1")
    assert (out / "acme_m2.md").read_text().startswith("answer from acme/m2")
    rows = json.loads((out / "summary.json").read_text())
    assert [row["model"] for row in rows] == ["m1", "acme/m2"]
    assert all(row["complete"] for row in rows)


def test_panel_with_an_incomplete_member_exits_1(env, tmp_path):
    out = tmp_path / "out"
    r = oc(env, "panel", "reviewer", "-m", "m1,cut", "-o", str(out), "--", "hi")
    assert r.returncode == 1
    assert (out / "cut.md").read_text().startswith("[oc] INCOMPLETE")


def test_blind_panel_names_no_model(env, tmp_path):
    out = tmp_path / "out"
    models = ["acme/bad-secret-model", "other/good-model"]
    r = oc(env, "panel", "reviewer", "-m", ",".join(models), "-o", str(out), "--blind", "--", "hi")
    visible = r.stdout + r.stderr + (out / "summary.json").read_text()
    for word in ("bad-secret-model", "good-model", "acme", "other"):
        assert word not in visible
    assert "[redacted]" in visible
    for row in json.loads((out / "summary.json").read_text()):
        assert not {"model", "cost", "tokens", "secs"} & row.keys()
    key = json.loads((out / "key.json").read_text())
    assert sorted(v["model"] for v in key.values()) == sorted(models)
    assert all({"cost", "tokens", "secs"} <= v.keys() for v in key.values())


def test_sigterm_stops_every_member_at_once(env, tmp_path):
    out = tmp_path / "out"
    p = subprocess.Popen([sys.executable, str(OC), "panel", "reviewer", "-m", "fast,slow1,slow2",
                          "-o", str(out), "-t", "600", "--", "hi"],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    pids = Path(env["OC_FAKE_PIDS"])
    deadline = time.time() + 10
    while time.time() < deadline and len(pids.read_text().split() if pids.exists() else []) < 2:
        time.sleep(0.1)
    start = time.time()
    p.send_signal(signal.SIGTERM)
    assert p.wait(timeout=10) == 130
    assert time.time() - start < 5
    time.sleep(0.2)
    for pid in map(int, pids.read_text().split()):
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


# worktrees

def test_builders_get_worktrees_and_clean_diffs(env, tmp_path, repo):
    out = tmp_path / "out"
    r = oc(env, "panel", "builder", "-m", "build1", "-o", str(out), "--worktree-from", str(repo), "--", "go")
    assert r.returncode == 0, r.stdout + r.stderr
    diff = (out / "build1.diff").read_text()
    assert "a.txt" in diff
    for junk in ("node_modules", ".DS_Store", ".pyc", "__pycache__"):
        assert junk not in diff
    assert git(repo, "status", "--porcelain") == ""


def test_committed_attachment_maps_into_the_worktree(env, tmp_path, repo):
    out = tmp_path / "out"
    r = oc(env, "panel", "builder", "-m", "m1", "-o", str(out), "--worktree-from", str(repo),
           "-f", str(repo / "design.md"), "--", "go")
    assert r.returncode == 0
    row = json.loads((out / "summary.json").read_text())[0]
    assert f"FILE:{out / 'wt-m1' / 'design.md'}:committed text" in row["stderr"]


def test_modified_attachment_is_refused(env, tmp_path, repo):
    (repo / "design.md").write_text("UNCOMMITTED EDIT\n")
    out = tmp_path / "out"
    r = oc(env, "panel", "builder", "-m", "m1", "-o", str(out), "--worktree-from", str(repo),
           "-f", str(repo / "design.md"), "--", "go")
    assert r.returncode == 1
    assert "uncommitted changes" in r.stderr
    assert len(git(repo, "worktree", "list").splitlines()) == 1


def test_untracked_attachment_is_attached_as_it_is(env, tmp_path, repo):
    (repo / "notes.md").write_text("new notes\n")
    out = tmp_path / "out"
    r = oc(env, "panel", "builder", "-m", "m1", "-o", str(out), "--worktree-from", str(repo),
           "-f", str(repo / "notes.md"), "--", "go")
    assert r.returncode == 0
    assert "isn't committed" in r.stdout
    row = json.loads((out / "summary.json").read_text())[0]
    assert f"FILE:{repo.resolve() / 'notes.md'}:new notes" in row["stderr"]


def test_clean_removes_the_worktrees(env, tmp_path, repo):
    out = tmp_path / "out"
    oc(env, "panel", "builder", "-m", "m1,m2", "-o", str(out), "--worktree-from", str(repo), "--", "go")
    assert len(git(repo, "worktree", "list").splitlines()) == 3
    r = oc(env, "clean", str(out))
    assert r.returncode == 0
    assert len(git(repo, "worktree", "list").splitlines()) == 1
    assert not (out / "wt-m1").exists()
    assert (out / "m1.diff").exists()
