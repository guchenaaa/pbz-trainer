#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PBZTrainer RPC 助手：通过 runtime/rpc.json 让游戏内模组执行 describe/list/inspect/call。

用法示例：
  python rpc.py describe --class PBZAchievementSubsystem
  python rpc.py list --class PBZQuest --limit 50
  python rpc.py inspect --object '{"kind":"class","name":"PBZAchievementSubsystem"}' --path Save
  python rpc.py inspect_all --object '{"kind":"pawn"}' --limit 80
  python rpc.py call --object '{"kind":"class","name":"PBZAchievementSubsystem"}' --func GetAllAchievementIDs
  python rpc.py call --object '{"kind":"pawn"}' --func K2_GetActorLocation
  python rpc.py call --object '{"kind":"pc"}' --func GetPlayerController --args '[]'

object / args 接受 JSON 字符串，也接受 @文件路径。
"""
import argparse
import json
import os
import sys
import time

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")


def load_runtime(explicit=None):
    if explicit:
        return os.path.abspath(explicit)
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            rt = json.load(f).get("runtime_dir")
        if rt and os.path.isdir(rt):
            return rt
    except (OSError, ValueError):
        pass
    raise SystemExit("找不到 runtime 目录，请用 --runtime 指定")


def load_json_arg(text, default):
    if text is None:
        return default
    if text.startswith("@"):
        with open(text[1:], encoding="utf-8") as f:
            return json.load(f)
    return json.loads(text)


def write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return
        except OSError:
            time.sleep(0.02)
    raise SystemExit("写入失败: " + path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["describe", "list", "inspect", "inspect_all", "call", "eval"])
    ap.add_argument("--runtime")
    ap.add_argument("--class", dest="class_name", default="")
    ap.add_argument("--func", default="")
    ap.add_argument("--object", default=None)
    ap.add_argument("--path", default="")
    ap.add_argument("--args", default="[]")
    ap.add_argument("--code", default="", help="eval 动作的 Lua 代码，可用 @文件路径")
    ap.add_argument("--limit", type=int, default=200)
    ap.add_argument("--timeout", type=float, default=8.0)
    args = ap.parse_args()

    rt = load_runtime(args.runtime)
    result_path = os.path.join(rt, "rpc_result.json")
    last_seq = 0
    if os.path.exists(result_path):
        try:
            with open(result_path, encoding="utf-8") as f:
                last_seq = int(json.load(f).get("seq", 0))
        except (OSError, ValueError):
            pass
    req = {"seq": last_seq + 1}
    if args.action == "describe":
        req.update({"op": "describe_class", "class": args.class_name})
    elif args.action == "list":
        req.update({"op": "list_objects", "class": args.class_name, "limit": args.limit})
    elif args.action == "inspect":
        req.update({"op": "inspect", "object": load_json_arg(args.object, {"kind": "pc"}), "path": args.path})
    elif args.action == "inspect_all":
        req.update({"op": "inspect_all", "object": load_json_arg(args.object, {"kind": "pc"}), "limit": args.limit})
    elif args.action == "call":
        req.update({"op": "call", "object": load_json_arg(args.object, {"kind": "pc"}),
                    "func": args.func, "args": load_json_arg(args.args, [])})
    elif args.action == "eval":
        code = args.code
        if code.startswith("@"):
            with open(code[1:], encoding="utf-8") as f:
                code = f.read()
        req.update({"op": "eval", "code": code})

    write_json_atomic(os.path.join(rt, "rpc.json"), req)
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        try:
            with open(result_path, encoding="utf-8") as f:
                res = json.load(f)
            if res.get("seq") == req["seq"]:
                try:
                    os.remove(os.path.join(rt, "rpc.json"))
                except OSError:
                    pass
                print(json.dumps(res, ensure_ascii=False, indent=2))
                return 0
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    try:
        os.remove(os.path.join(rt, "rpc.json"))
    except OSError:
        pass
    print("超时：模组没有返回 seq=%d 的结果（游戏是否在运行、是否已加载 v2.3 模组？）" % req["seq"])
    return 2


if __name__ == "__main__":
    sys.exit(main())
