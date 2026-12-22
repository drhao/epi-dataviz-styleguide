#!/usr/bin/env python3
"""
update_skill.py — 檢查本 skill 有沒有新版本;使用者同意後,把已安裝的 skill 更新到指定版本。

只用 Python 標準函式庫與 git。規則(什麼時候檢查、什麼時候可以更新)寫在
SKILL.md 的「Version Check」;本腳本負責把那些規則做成固定、可測試的步驟。

用法(<skill> = 本 skill 的資料夾,也就是 SKILL.md 所在處):

    python3 <skill>/scripts/update_skill.py check           # 到期才連網;印出一行結果
    python3 <skill>/scripts/update_skill.py check --force   # 使用者主動問「有沒有新版」時
    python3 <skill>/scripts/update_skill.py apply vX.Y.Z    # 只在使用者明確同意後執行
    python3 <skill>/scripts/update_skill.py off             # 關閉檢查
    python3 <skill>/scripts/update_skill.py on              # 重新開啟

check 的輸出(第一個詞固定,方便判讀):

    skip: …               檢查已關閉,或距離上次檢查還不夠久 → 什麼都不用做
    up-to-date: …         已是最新 → 什麼都不用說
    update-available: …   有新版 → 先完成使用者的工作,最後再告知並詢問是否更新
    failed: …             連不上或沒有 git → 什麼都不用說

它會做的事:
  - check:對固定的官方 repo 執行 `git ls-remote`,只讀取版本標籤清單
  - apply:從同一個 repo 下載指定標籤,先把現有 skill 完整備份到
           ~/.epidemic-dataviz-backups/,再整個資料夾換成新版;任何一步失敗都還原
它不會做的事:
  - 不傳送任何使用者資料;不從其他網址下載;不執行下載內容裡的任何程式
  - 沒有 apply 就不會更動 skill 的任何檔案(只寫 .last-update-check 這一行紀錄)
"""
import datetime as _dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_URL = "https://github.com/drhao/epi-dataviz-styleguide"
RELEASES_URL = REPO_URL + "/releases"
SKILL_NAME = "epidemic-dataviz"
SKILL_SUBDIR = "skill"            # skill 在 repo 裡的資料夾
STATE_FILE = ".last-update-check"
OK_INTERVAL_DAYS = 30             # 檢查成功後,隔多久再查
FAILED_INTERVAL_DAYS = 7          # 檢查失敗後,隔多久再試
BACKUP_ROOT = Path.home() / ".epidemic-dataviz-backups"

SKILL_DIR = Path(__file__).resolve().parent.parent
TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")

# 讀遠端時:不跳出帳密提示;連上後 10 秒沒有資料就放棄
_GIT_NET = ["git", "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=10"]
_GIT_ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0")


class UpdateError(Exception):
    """更新無法進行或失敗(此時已安裝的 skill 維持原狀)。"""


# ---------------------------------------------------------------- 版本與狀態

def parse_version(text):
    """'v1.2.0' 或 '1.2.0' → (1, 2, 0);格式不對回傳 None。"""
    m = TAG_RE.match(text if text.startswith("v") else "v" + text)
    return tuple(int(g) for g in m.groups()) if m else None


def read_skill_meta(skill_dir):
    """讀 SKILL.md frontmatter 的 name 與 metadata.version。回傳 (name, version)。"""
    try:
        text = (Path(skill_dir) / "SKILL.md").read_text(encoding="utf-8")
    except OSError:
        return None, None
    if not text.startswith("---\n"):
        return None, None
    end = text.find("\n---", 4)
    front = text[4:end] if end > 0 else ""
    name = re.search(r"^name:\s*(\S+)\s*$", front, re.MULTILINE)
    version = re.search(r'^\s+version:\s*"?(\d+\.\d+\.\d+)"?\s*$', front, re.MULTILINE)
    return (name.group(1) if name else None,
            version.group(1) if version else None)


def read_state(skill_dir):
    """回傳 ('off', None)、('ok' | 'failed', date) 或 (None, None)(沒有紀錄)。"""
    try:
        line = (Path(skill_dir) / STATE_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return None, None
    if line == "off":
        return "off", None
    parts = line.split()
    try:
        when = _dt.date.fromisoformat(parts[0])
    except (IndexError, ValueError):
        return None, None
    result = parts[1] if len(parts) > 1 and parts[1] in ("ok", "failed") else "ok"
    return result, when


def write_state(skill_dir, content):
    """寫入狀態;資料夾唯讀時回傳 False(不視為錯誤)。"""
    try:
        (Path(skill_dir) / STATE_FILE).write_text(content + "\n", encoding="utf-8")
        return True
    except OSError:
        return False


def is_due(state, when, today):
    if state == "off":
        return False
    if state is None or when is None:
        return True
    days = (today - when).days
    return days >= (OK_INTERVAL_DAYS if state == "ok" else FAILED_INTERVAL_DAYS)


def latest_remote_tag(repo_url=REPO_URL):
    """遠端最新的 vX.Y.Z 標籤;連不上或沒有 git 時丟出 UpdateError。"""
    try:
        out = subprocess.run(
            _GIT_NET + ["ls-remote", "--tags", "--refs", repo_url, "v*"],
            capture_output=True, text=True, env=_GIT_ENV, timeout=60,
        )
    except FileNotFoundError:
        raise UpdateError("找不到 git")
    except subprocess.TimeoutExpired:
        raise UpdateError("連線逾時")
    if out.returncode != 0:
        raise UpdateError("無法讀取遠端標籤")
    tags = []
    for line in out.stdout.splitlines():
        name = line.rsplit("refs/tags/", 1)[-1].strip()
        if parse_version(name):
            tags.append(name)
    if not tags:
        raise UpdateError("遠端沒有版本標籤")
    return max(tags, key=parse_version)


# ---------------------------------------------------------------- check

def check(skill_dir=SKILL_DIR, repo_url=REPO_URL, force=False, today=None):
    """回傳一行結果字串(見檔頭說明)。"""
    today = today or _dt.date.today()
    state, when = read_state(skill_dir)
    if state == "off" and not force:
        return "skip: 版本檢查已關閉"
    if not force and not is_due(state, when, today):
        return f"skip: 上次檢查 {when.isoformat()},尚未到期"

    _, installed = read_skill_meta(skill_dir)
    if not installed:
        return "failed: 讀不到已安裝的版本號(SKILL.md 的 metadata.version)"

    keep_off = state == "off"       # --force 不會把使用者關掉的檢查重新打開
    try:
        latest = latest_remote_tag(repo_url)
    except UpdateError as e:
        if not keep_off:
            write_state(skill_dir, f"{today.isoformat()} failed")
        return f"failed: {e}"
    if not keep_off:
        write_state(skill_dir, f"{today.isoformat()} ok")

    if parse_version(latest) > parse_version(installed):
        return (f"update-available: 已安裝 {installed},最新 {latest[1:]};"
                f"更新說明 {RELEASES_URL};使用者同意後執行 apply {latest}")
    return f"up-to-date: 已安裝 {installed},最新 {latest[1:]}"


# ---------------------------------------------------------------- apply

def is_repo_checkout(skill_dir):
    """skill 資料夾是不是指引 repo 的工作目錄本身(維護者的 clone)。"""
    parent = Path(skill_dir).parent
    return (Path(skill_dir).name == SKILL_SUBDIR
            and (parent / ".git").exists()
            and (parent / "tokens" / "palette.json").exists())


def _find_symlinks(root):
    return [p for p in Path(root).rglob("*") if p.is_symlink()]


def fetch_release(tag, dest, repo_url=REPO_URL):
    """把指定標籤下載到 dest,回傳其中的 skill 資料夾。不執行下載內容。"""
    try:
        out = subprocess.run(
            _GIT_NET + ["clone", "--quiet", "--depth", "1", "--branch", tag,
                        repo_url, str(dest)],
            capture_output=True, text=True, env=_GIT_ENV, timeout=300,
        )
    except FileNotFoundError:
        raise UpdateError("找不到 git")
    except subprocess.TimeoutExpired:
        raise UpdateError("下載逾時")
    if out.returncode != 0:
        raise UpdateError(f"無法下載 {tag}(標籤不存在或連不上)")
    new_skill = Path(dest) / SKILL_SUBDIR
    name, version = read_skill_meta(new_skill)
    if name != SKILL_NAME:
        raise UpdateError("下載內容不是本 skill(SKILL.md 的 name 不符)")
    if version != tag[1:]:
        raise UpdateError(f"下載內容的版本({version})與標籤 {tag} 不符")
    if _find_symlinks(new_skill):
        raise UpdateError("下載內容含符號連結,拒絕安裝")
    return new_skill


def apply(tag, skill_dir=SKILL_DIR, repo_url=REPO_URL, backup_root=BACKUP_ROOT,
          now=None):
    """
    把 skill_dir 更新到 tag。成功回傳 (舊版本, 新版本, 備份路徑);
    失敗丟出 UpdateError,且 skill_dir 維持(或還原為)原狀。
    """
    skill_dir = Path(skill_dir)
    if not parse_version(tag) or not tag.startswith("v"):
        raise UpdateError(f"版本格式應為 vX.Y.Z,收到「{tag}」")
    name, installed = read_skill_meta(skill_dir)
    if name != SKILL_NAME or not installed:
        raise UpdateError("這個資料夾不像是已安裝的本 skill")
    if is_repo_checkout(skill_dir):
        raise UpdateError("這是指引 repo 的工作目錄,請改用 git pull 更新,"
                          "本腳本不會覆寫它")
    if parse_version(tag) <= parse_version(installed):
        raise UpdateError(f"{tag} 沒有比已安裝的 {installed} 新,不需更新")

    parent = skill_dir.parent
    stamp = (now or _dt.datetime.now()).strftime("%Y%m%d-%H%M%S")
    staged = parent / f".{SKILL_NAME}-staging-{os.getpid()}"
    retired = parent / f".{SKILL_NAME}-old-{os.getpid()}"
    backup = Path(backup_root) / f"{SKILL_NAME}-{installed}-{stamp}"

    with tempfile.TemporaryDirectory(prefix="epi-dataviz-update-") as tmp:
        new_skill = fetch_release(tag, Path(tmp) / "repo", repo_url)
        try:
            # 1. 備份放在 skills 目錄之外,免得被當成另一個同名 skill 載入
            Path(backup_root).mkdir(parents=True, exist_ok=True)
            shutil.copytree(skill_dir, backup, symlinks=True)
            # 2. 新版先完整放到旁邊,再用兩次改名換上去
            shutil.copytree(new_skill, staged)
        except OSError as e:
            shutil.rmtree(staged, ignore_errors=True)
            raise UpdateError(f"準備階段失敗,未更動已安裝的 skill:{e}")

    state_file = skill_dir / STATE_FILE
    if state_file.exists():           # 保留使用者的檢查設定(含 off)
        shutil.copy2(state_file, staged / STATE_FILE)

    try:
        skill_dir.rename(retired)
    except OSError as e:
        shutil.rmtree(staged, ignore_errors=True)
        raise UpdateError(f"無法移開現有資料夾,未更動已安裝的 skill:{e}")
    try:
        staged.rename(skill_dir)
    except OSError as e:
        retired.rename(skill_dir)     # 還原
        shutil.rmtree(staged, ignore_errors=True)
        raise UpdateError(f"換上新版失敗,已還原:{e}")
    shutil.rmtree(retired, ignore_errors=True)
    return installed, tag[1:], backup


# ---------------------------------------------------------------- CLI

def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "check" and argv[2:] in ([], ["--force"]):
        print(check(force=bool(argv[2:])))
        return 0
    if cmd == "apply" and len(argv) == 3:
        try:
            old, new, backup = apply(argv[2])
        except UpdateError as e:
            print(f"failed: {e}")
            return 1
        print(f"updated: {old} -> {new}")
        print(f"backup: {backup}")
        print("next: 重新讀取 SKILL.md 後再繼續畫圖;"
              "若使用者改過舊版內容,可從備份取回")
        return 0
    if cmd == "off" and len(argv) == 2:
        ok = write_state(SKILL_DIR, "off")
        print("off: 已關閉版本檢查" if ok else "failed: 無法寫入設定")
        return 0 if ok else 1
    if cmd == "on" and len(argv) == 2:
        try:
            (SKILL_DIR / STATE_FILE).unlink()
        except FileNotFoundError:
            pass
        except OSError:
            print("failed: 無法寫入設定")
            return 1
        print("on: 已開啟版本檢查")
        return 0
    print(__doc__.strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
