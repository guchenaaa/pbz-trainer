#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PBZTrainer RPC 客户端（供分析脚本使用）。"""
import json
import os
import time

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")


def default_runtime(explicit=None):
    if explicit:
        return os.path.abspath(explicit)
    with open(SETTINGS_PATH, encoding="utf-8") as f:
        rt = json.load(f).get("runtime_dir")
    if not rt or not os.path.isdir(rt):
        raise RuntimeError("runtime dir not found")
    return rt


def decode(x):
    if isinstance(x, dict):
        if "map" in x and isinstance(x["map"], list):
            out = {}
            for pair in x["map"]:
                out[str(pair.get("key"))] = decode(pair.get("value"))
            return out
        if "array" in x and isinstance(x["array"], list):
            return [decode(i) for i in x["array"]]
    return x


def write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except OSError:
            time.sleep(0.02)
    raise RuntimeError("write failed: " + path)


class Rpc:
    def __init__(self, runtime=None):
        self.runtime = default_runtime(runtime)
        self.result_path = os.path.join(self.runtime, "rpc_result.json")
        self.seq = 0
        try:
            with open(self.result_path, encoding="utf-8") as f:
                self.seq = int(json.load(f).get("seq", 0))
        except (OSError, ValueError):
            pass

    def call(self, op, timeout=12.0, **kwargs):
        self.seq += 1
        req = {"seq": self.seq, "op": op}
        req.update(kwargs)
        write_json_atomic(os.path.join(self.runtime, "rpc.json"), req)
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with open(self.result_path, encoding="utf-8") as f:
                    res = json.load(f)
                if res.get("seq") == self.seq:
                    try:
                        os.remove(os.path.join(self.runtime, "rpc.json"))
                    except OSError:
                        pass
                    return res
            except (OSError, ValueError):
                pass
            time.sleep(0.12)
        try:
            os.remove(os.path.join(self.runtime, "rpc.json"))
        except OSError:
            pass
        raise TimeoutError("rpc timeout seq=%d op=%s" % (self.seq, op))

    def eval(self, code, timeout=15.0):
        """执行 Lua，返回 (ok, decoded_result_or_error)。"""
        res = self.call("eval", timeout=timeout, code=code)
        result = res.get("result") or {}
        if result.get("error"):
            return False, result["error"]
        return True, decode(result.get("value"))

    def describe(self, cls, timeout=15.0):
        res = self.call("describe_class", timeout=timeout, **{"class": cls})
        return res.get("result")

    def list_objects(self, cls, limit=200, timeout=15.0):
        res = self.call("list_objects", timeout=timeout, **{"class": cls, "limit": limit})
        return res.get("result")

    def inspect(self, obj, path="", timeout=15.0):
        res = self.call("inspect", timeout=timeout, object=obj, path=path)
        return decode((res.get("result") or {}).get("value"))

    def call_obj(self, obj, func, args=None, timeout=15.0):
        res = self.call("call", timeout=timeout, object=obj, func=func, args=args or [])
        return res.get("result")
