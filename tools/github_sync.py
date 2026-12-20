#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把本地修改通过 GitHub REST API 提交到指定仓库，不依赖 git 命令。"""
import argparse
import base64
import contextlib
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
CONFIG_PATH = TOOLS_DIR / "github_sync.json"
STATE_PATH = TOOLS_DIR / "github_sync_state.json"
API = "https://api.github.com"

ROOT_FILES = [
    ".gitignore", "README.md", "manager.py", "requirements-build.txt",
    "build_exe.ps1", "settings.example.json",
]
INCLUDE_DIRS = ["assets", "data", "launcher", "mod", "tools", ".github"]
EXCLUDED_NAMES = {"__pycache__", ".git", "backups", "analysis", "loader", "build", "build_onedir", "dist", "release"}
EXCLUDED_FILES = {
    "settings.json", "positions.json", "tools/github_sync.json",
    "tools/github_sync_state.json", "tools/github_sync.log",
}


def is_excluded(path):
    p = path.replace("\\", "/")
    if p in EXCLUDED_FILES:
        return True
    parts = p.split("/")
    if any(part in EXCLUDED_NAMES for part in parts):
        return True
    if p.endswith(".pyc") or p.endswith(".pyo"):
        return True
    return False


def collect_files():
    files = []
    for name in ROOT_FILES + sorted(p.name for p in ROOT.glob("pages_*.py")):
        p = ROOT / name
        if p.is_file():
            files.append(name)
    for dname in INCLUDE_DIRS:
        base = ROOT / dname
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file():
                rel = p.relative_to(ROOT).as_posix()
                if not is_excluded(rel):
                    files.append(rel)
    return sorted(set(files))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 128), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_config():
    cfg = load_json(CONFIG_PATH, {})
    if not isinstance(cfg, dict):
        cfg = {}
    for key, env in (("owner", "PBZ_GH_OWNER"), ("repo", "PBZ_GH_REPO"), ("branch", "PBZ_GH_BRANCH")):
        if not cfg.get(key) and os.environ.get(env):
            cfg[key] = os.environ[env]
    return cfg


def get_token(cfg):
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if not token and cfg.get("token_file"):
        try:
            token = Path(os.path.expandvars(os.path.expanduser(cfg["token_file"]))).read_text(encoding="utf-8").strip()
        except OSError:
            token = ""
    return token.strip()


def api(token, method, path, body=None):
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pbz-trainer-sync",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            raw = r.read()
            return r.status, (json.loads(raw.decode("utf-8")) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(raw).get("message", raw)
        except ValueError:
            msg = raw
        return e.code, {"message": msg}


def collect_state(files):
    return {rel: sha256_file(ROOT / rel) for rel in files}


def dry_run(files):
    state = load_json(STATE_PATH, {})
    if not isinstance(state, dict):
        state = {}
    changed = []
    for rel in files:
        h = sha256_file(ROOT / rel)
        if state.get(rel) != h:
            changed.append(rel)
    deleted = sorted(set(state) - set(files))
    print("files", len(files), "changed", len(changed), "deleted", len(deleted))
    for rel in changed[:40]:
        print("  M", rel)
    if len(changed) > 40:
        print("  ...", len(changed) - 40, "more")
    for rel in deleted:
        print("  D", rel)
    return 0


def sync(files, cfg, token, message):
    owner, repo = cfg.get("owner"), cfg.get("repo")
    branch = cfg.get("branch") or "main"
    if not owner or not repo:
        print("missing owner/repo in tools/github_sync.json", file=sys.stderr)
        return 2
    code, info = api(token, "GET", "/repos/%s/%s" % (owner, repo))
    if code == 404 and cfg.get("create_if_missing"):
        code, info = api(token, "POST", "/user/repos", {
            "name": repo, "private": bool(cfg.get("private", True)),
            "description": cfg.get("description") or "PBZ trainer", "auto_init": False,
        })
    if code not in (200, 201):
        print("repo access failed", code, info, file=sys.stderr)
        return 3
    branch = branch or info.get("default_branch") or "main"
    local = collect_state(files)
    old = load_json(STATE_PATH, {})
    if not isinstance(old, dict):
        old = {}
    changed = [rel for rel in files if old.get(rel) != local[rel]]
    deleted = [rel for rel in old if rel not in local]
    if not changed and not deleted and old:
        print("no changes")
        return 0

    code, ref = api(token, "GET", "/repos/%s/%s/git/ref/heads/%s" % (owner, repo, branch))
    if code in (404, 409):
        # Empty repository: build initial tree and first commit.
        tree = []
        for rel in files:
            raw = (ROOT / rel).read_bytes()
            code, blob = api(token, "POST", "/repos/%s/%s/git/blobs" % (owner, repo),
                             {"content": base64.b64encode(raw).decode("ascii"), "encoding": "base64"})
            if code not in (200, 201):
                print("blob failed", rel, code, blob, file=sys.stderr)
                return 4
            tree.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        code, new_tree = api(token, "POST", "/repos/%s/%s/git/trees" % (owner, repo), {"tree": tree})
        if code not in (200, 201):
            print("tree failed", code, new_tree, file=sys.stderr)
            return 5
        code, commit = api(token, "POST", "/repos/%s/%s/git/commits" % (owner, repo),
                           {"message": message, "tree": new_tree["sha"]})
        if code not in (200, 201):
            print("initial commit failed", code, commit, file=sys.stderr)
            return 6
        code, created = api(token, "POST", "/repos/%s/%s/git/refs" % (owner, repo),
                            {"ref": "refs/heads/" + branch, "sha": commit["sha"]})
        if code not in (200, 201):
            print("ref create failed", code, created, file=sys.stderr)
            return 7
        save_json(STATE_PATH, local)
        print("initial push", commit.get("sha"), "files", len(files))
        return 0
    if code != 200:
        print("ref lookup failed", code, ref, file=sys.stderr)
        return 8
    parent_sha = ref["object"]["sha"]
    code, parent = api(token, "GET", "/repos/%s/%s/git/commits/%s" % (owner, repo, parent_sha))
    if code != 200:
        print("commit lookup failed", code, parent, file=sys.stderr)
        return 9
    tree_entries = []
    for rel in changed:
        raw = (ROOT / rel).read_bytes()
        code, blob = api(token, "POST", "/repos/%s/%s/git/blobs" % (owner, repo),
                         {"content": base64.b64encode(raw).decode("ascii"), "encoding": "base64"})
        if code not in (200, 201):
            print("blob failed", rel, code, blob, file=sys.stderr)
            return 4
        tree_entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    for rel in deleted:
        tree_entries.append({"path": rel, "mode": "100644", "type": "blob", "sha": None})
    if not tree_entries:
        save_json(STATE_PATH, local)
        print("no content changes")
        return 0
    code, new_tree = api(token, "POST", "/repos/%s/%s/git/trees" % (owner, repo),
                         {"base_tree": parent["tree"]["sha"], "tree": tree_entries})
    if code not in (200, 201):
        print("tree failed", code, new_tree, file=sys.stderr)
        return 5
    code, commit = api(token, "POST", "/repos/%s/%s/git/commits" % (owner, repo),
                       {"message": message, "tree": new_tree["sha"], "parents": [parent_sha]})
    if code not in (200, 201):
        print("commit failed", code, commit, file=sys.stderr)
        return 6
    code, updated = api(token, "PATCH", "/repos/%s/%s/git/refs/heads/%s" % (owner, repo, branch),
                        {"sha": commit["sha"], "force": False})
    if code != 200:
        print("ref update failed", code, updated, file=sys.stderr)
        return 7
    save_json(STATE_PATH, local)
    print("pushed", commit.get("sha"), "changed", len(changed), "deleted", len(deleted))
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--message", default="")
    parser.add_argument("--auto", action="store_true", help="quiet no-token exit for scheduled task")
    args = parser.parse_args()
    if args.dry_run:
        return dry_run(collect_files())
    if args.auto:
        with open(TOOLS_DIR / "github_sync.log", "a", encoding="utf-8") as logf:
            with contextlib.redirect_stdout(logf), contextlib.redirect_stderr(logf):
                logf.write("\n[" + time.strftime("%Y-%m-%d %H:%M:%S") + "]\n")
                return run_sync(args)
    return run_sync(args)


def run_sync(args):
    files = collect_files()
    cfg = load_config()
    token = get_token(cfg)
    if not token:
        msg = "GitHub token not configured; create tools/github_sync.json and token file (or GITHUB_TOKEN)."
        print(msg, file=sys.stderr)
        return 0 if args.auto else 2
    message = args.message or ("Auto sync " + time.strftime("%Y-%m-%d %H:%M:%S"))
    return sync(files, cfg, token, message)


if __name__ == "__main__":
    sys.exit(main())
