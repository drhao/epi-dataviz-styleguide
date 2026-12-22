"""
test_update_skill.py — scripts/update_skill.py 的測試(版本檢查與同意後更新)。

不連網:每個測試用暫存資料夾建一個本機 git repo 充當「遠端」。
只需要 Python 標準函式庫與 git;有沒有 pytest 都能跑:

    python skill/tests/test_update_skill.py
    pytest skill/tests/test_update_skill.py
"""
import datetime as dt
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import update_skill as us  # noqa: E402

HAS_GIT = shutil.which("git") is not None
if not HAS_GIT and "pytest" in sys.modules:           # pytest 執行且沒有 git → 整檔略過
    import pytest
    pytest.skip("需要 git", allow_module_level=True)
TODAY = dt.date(2026, 12, 22)


# ------------------------------------------------------------ 測試用的假環境

def _git(repo, *args):
    subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True,
    )


def _skill_md(version, name="epidemic-dataviz"):
    return (f'---\nname: {name}\ndescription: test\nmetadata:\n'
            f'  version: "{version}"\n---\n\n# body {version}\n')


def _write_skill(skill_dir, version, extra=None):
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(_skill_md(version), encoding="utf-8")
    (skill_dir / "scripts" / "marker.txt").write_text(version, encoding="utf-8")
    for rel, content in (extra or {}).items():
        (skill_dir / rel).write_text(content, encoding="utf-8")


class Env:
    """一個假遠端 repo + 一份已安裝的 skill + 備份位置,用完即刪。"""

    def __init__(self, installed="1.2.0"):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-update-skill-"))
        self.remote = self.tmp / "remote"
        self.skill = self.tmp / "skills" / "epidemic-dataviz"
        self.backups = self.tmp / "backups"
        self.remote.mkdir()
        _git(self.remote, "init", "-q")
        _write_skill(self.skill, installed, {"old-only.txt": "user file"})

    def release(self, version, tag=None, mutate=None):
        """在假遠端發一版:skill/ 內容為該版本,並打標籤。"""
        skill = self.remote / "skill"
        if skill.exists():
            shutil.rmtree(skill)
        _write_skill(skill, version)
        if mutate:
            mutate(skill)
        _git(self.remote, "add", "-A")
        _git(self.remote, "commit", "-q", "-m", f"release {version}")
        _git(self.remote, "tag", tag or f"v{version}")

    def check(self, **kw):
        return us.check(skill_dir=self.skill, repo_url=str(self.remote),
                        today=kw.pop("today", TODAY), **kw)

    def apply(self, tag):
        return us.apply(tag, skill_dir=self.skill, repo_url=str(self.remote),
                        backup_root=self.backups)

    def state(self):
        p = self.skill / us.STATE_FILE
        return p.read_text(encoding="utf-8").strip() if p.exists() else None

    def installed(self):
        return us.read_skill_meta(self.skill)[1]

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def _raises(fn, *args):
    try:
        fn(*args)
    except us.UpdateError as e:
        return str(e)
    raise AssertionError("預期丟出 UpdateError")


# ------------------------------------------------------------ 純邏輯

def test_parse_version():
    assert us.parse_version("v1.2.0") == (1, 2, 0)
    assert us.parse_version("1.10.3") == (1, 10, 3)
    assert us.parse_version("v1.2") is None
    assert us.parse_version("v1.2.0-rc1") is None
    assert us.parse_version("main") is None
    # 版本要按數字比,不是按字串比
    assert us.parse_version("v1.10.0") > us.parse_version("v1.9.0")


def test_is_due():
    day = dt.timedelta(days=1)
    assert us.is_due(None, None, TODAY) is True                # 沒有紀錄
    assert us.is_due("off", None, TODAY) is False
    assert us.is_due("ok", TODAY - 29 * day, TODAY) is False
    assert us.is_due("ok", TODAY - 30 * day, TODAY) is True
    assert us.is_due("failed", TODAY - 6 * day, TODAY) is False
    assert us.is_due("failed", TODAY - 7 * day, TODAY) is True


def test_read_state_formats():
    tmp = Path(tempfile.mkdtemp())
    try:
        f = tmp / us.STATE_FILE
        assert us.read_state(tmp) == (None, None)
        f.write_text("off\n")
        assert us.read_state(tmp) == ("off", None)
        f.write_text("2026-12-01 failed\n")
        assert us.read_state(tmp) == ("failed", dt.date(2026, 12, 1))
        f.write_text("2026-12-01\n")                     # 只有日期 → 視為 ok
        assert us.read_state(tmp) == ("ok", dt.date(2026, 12, 1))
        f.write_text("garbage\n")                        # 看不懂 → 當作沒有紀錄
        assert us.read_state(tmp) == (None, None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_read_skill_meta_missing_version():
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "SKILL.md").write_text("---\nname: epidemic-dataviz\n---\n")
        assert us.read_skill_meta(tmp) == ("epidemic-dataviz", None)
        assert us.read_skill_meta(tmp / "nope") == (None, None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------ check

def test_check_up_to_date_and_records_ok():
    env = Env("1.2.0")
    try:
        env.release("1.2.0")
        assert env.check().startswith("up-to-date:")
        assert env.state() == "2026-12-22 ok"
    finally:
        env.close()


def test_check_update_available_picks_highest_tag():
    env = Env("1.2.0")
    try:
        for v in ("1.2.0", "1.9.0", "1.10.0"):
            env.release(v)
        out = env.check()
        assert out.startswith("update-available:")
        assert "最新 1.10.0" in out and "apply v1.10.0" in out
    finally:
        env.close()


def test_check_skips_when_recent_or_off():
    env = Env("1.2.0")
    try:
        env.release("1.3.0")
        us.write_state(env.skill, "2026-12-10 ok")
        assert env.check().startswith("skip:")
        assert env.state() == "2026-12-10 ok"            # 沒連網,紀錄不變
        us.write_state(env.skill, "off")
        assert env.check().startswith("skip:")
    finally:
        env.close()


def test_check_force_ignores_interval_but_keeps_off():
    env = Env("1.2.0")
    try:
        env.release("1.3.0")
        us.write_state(env.skill, "2026-12-10 ok")
        assert env.check(force=True).startswith("update-available:")
        us.write_state(env.skill, "off")
        assert env.check(force=True).startswith("update-available:")
        assert env.state() == "off"                      # 使用者關掉的不會被打開
    finally:
        env.close()


def test_check_failure_is_recorded_and_retried_after_7_days():
    env = Env("1.2.0")
    try:
        shutil.rmtree(env.remote)                        # 模擬連不上
        assert env.check().startswith("failed:")
        assert env.state() == "2026-12-22 failed"
        later = TODAY + dt.timedelta(days=6)
        assert env.check(today=later).startswith("skip:")
        later = TODAY + dt.timedelta(days=7)
        assert env.check(today=later).startswith("failed:")
    finally:
        env.close()


def test_check_never_touches_skill_files():
    env = Env("1.2.0")
    try:
        env.release("1.3.0")
        env.check()
        assert env.installed() == "1.2.0"
        assert (env.skill / "old-only.txt").exists()
    finally:
        env.close()


# ------------------------------------------------------------ apply

def test_apply_replaces_skill_and_backs_up():
    env = Env("1.2.0")
    try:
        env.release("1.2.0")
        env.release("1.3.0")
        us.write_state(env.skill, "off")
        old, new, backup = env.apply("v1.3.0")
        assert (old, new) == ("1.2.0", "1.3.0")
        assert env.installed() == "1.3.0"
        assert (env.skill / "scripts" / "marker.txt").read_text() == "1.3.0"
        assert not (env.skill / "old-only.txt").exists()        # 整個資料夾換新
        # 舊版完整留在備份裡,且備份不在 skills 目錄內
        assert us.read_skill_meta(backup)[1] == "1.2.0"
        assert (backup / "old-only.txt").read_text() == "user file"
        assert env.skill.parent not in backup.parents
        assert env.state() == "off"                             # 設定保留
        leftovers = [p.name for p in env.skill.parent.iterdir()]
        assert leftovers == ["epidemic-dataviz"], leftovers     # 沒有殘留暫存
    finally:
        env.close()


def _assert_untouched(env, version="1.2.0"):
    assert env.installed() == version
    assert (env.skill / "old-only.txt").read_text() == "user file"
    assert [p.name for p in env.skill.parent.iterdir()] == ["epidemic-dataviz"]


def test_apply_rejects_bad_or_not_newer_versions():
    env = Env("1.2.0")
    try:
        env.release("1.1.0")
        env.release("1.2.0")
        for tag in ("main", "1.3.0", "v1.3", "v1.3.0; rm -rf ~", "--upload-pack=x"):
            assert "版本格式" in _raises(env.apply, tag)
        assert "不需更新" in _raises(env.apply, "v1.2.0")
        assert "不需更新" in _raises(env.apply, "v1.1.0")        # 不降版
        _assert_untouched(env)
    finally:
        env.close()


def test_apply_missing_tag_leaves_skill_untouched():
    env = Env("1.2.0")
    try:
        env.release("1.2.0")
        assert "無法下載" in _raises(env.apply, "v9.9.9")
        _assert_untouched(env)
        assert not env.backups.exists()
    finally:
        env.close()


def test_apply_rejects_download_whose_version_differs_from_tag():
    env = Env("1.2.0")
    try:
        env.release("1.3.0", tag="v1.4.0")                # 標籤與內容不符
        assert "不符" in _raises(env.apply, "v1.4.0")
        _assert_untouched(env)
    finally:
        env.close()


def test_apply_rejects_wrong_skill_name_and_symlinks():
    env = Env("1.2.0")
    try:
        env.release("1.3.0", mutate=lambda s: (s / "SKILL.md").write_text(
            _skill_md("1.3.0", name="something-else"), encoding="utf-8"))
        assert "name 不符" in _raises(env.apply, "v1.3.0")
        _assert_untouched(env)
        if hasattr(os, "symlink"):
            env.release("1.4.0", mutate=lambda s: os.symlink(
                "/etc/hosts", s / "scripts" / "link"))
            assert "符號連結" in _raises(env.apply, "v1.4.0")
            _assert_untouched(env)
    finally:
        env.close()


def test_apply_refuses_repo_checkout():
    env = Env("1.2.0")
    try:
        env.release("1.3.0")
        # 把「已安裝的 skill」擺成維護者 clone 的樣子:<repo>/skill + .git + tokens/
        repo = env.tmp / "checkout"
        (repo / ".git").mkdir(parents=True)
        (repo / "tokens").mkdir()
        (repo / "tokens" / "palette.json").write_text("{}")
        checkout_skill = repo / "skill"
        shutil.copytree(env.skill, checkout_skill)
        msg = _raises(lambda t: us.apply(t, skill_dir=checkout_skill,
                                         repo_url=str(env.remote),
                                         backup_root=env.backups), "v1.3.0")
        assert "git pull" in msg
        assert us.read_skill_meta(checkout_skill)[1] == "1.2.0"
    finally:
        env.close()


def test_apply_refuses_folder_that_is_not_this_skill():
    env = Env("1.2.0")
    try:
        env.release("1.3.0")
        (env.skill / "SKILL.md").write_text("# no frontmatter\n")
        assert "不像是" in _raises(env.apply, "v1.3.0")
    finally:
        env.close()


# ------------------------------------------------------------ 直接執行

def _run_all():
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    if not HAS_GIT:
        print("⊘ 找不到 git,略過全部測試")
        return 0
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ✓ {name}")
        except Exception as e:                            # noqa: BLE001
            failed += 1
            print(f"  ✗ {name}: {type(e).__name__}: {e}")
    print(f"\n  update_skill:共 {len(tests)} 項  ✓ {len(tests) - failed}  ✗ {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_run_all())
