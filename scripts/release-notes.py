#!/usr/bin/env python3
"""
自动生成 / 更新 GitHub Release 说明（含累计更新日志）。

由 .github/workflows/Upstream-Sync.yml 在编译成功后调用：
  - 顶部：项目说明 + 当前固件清单（文件名、大小、更新时间、SHA256，取自 Release 资产 digest）
  - 下方：更新日志，夹在 <!-- CHANGELOG:BEGIN --> / <!-- CHANGELOG:END --> 之间，
          每条 "### 时间 · 提交" 记录本次同步进来的上游提交，最多保留 MAX_ENTRIES 条

同一提交重复构建（手动 / 强制触发）只刷新第一条，不产生重复记录。
整个 Release 正文每次都会被重写，手工修改会被覆盖。

用法：
  python3 scripts/release-notes.py --tag 25.12.6 --version 25.12.6 \
      --commit <sha> [--commits-file commits.md] [--dry-run]
"""

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.github.com"
TZ8 = timezone(timedelta(hours=8))
MARK_BEGIN = "<!-- CHANGELOG:BEGIN -->"
MARK_END = "<!-- CHANGELOG:END -->"
ENTRY_SEP = "<!-- ENTRY -->"
MAX_ENTRIES = 8


def log(msg):
    print("[release-notes] " + msg)


def api(method, path, token, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "yaof-release-notes")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def human(n):
    return "%.1f MB" % (n / 1048576)


def parse_entries(body):
    if MARK_BEGIN not in body or MARK_END not in body:
        return []
    seg = body.split(MARK_BEGIN, 1)[1].split(MARK_END, 1)[0]
    return [e.strip() for e in seg.split(ENTRY_SEP) if e.strip()]


def add_entry(entries, entry, short):
    """同一提交只刷新首条，否则插到最前。返回是否命中去重。"""
    if entries and ("`%s`" % short) in entries[0].split("\n")[0]:
        entries[0] = entry
        return True
    entries.insert(0, entry)
    return False


def fmt_time(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(TZ8).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso[:16].replace("T", " ")


def compose(version, assets, entries):
    out = []
    a = out.append
    a("基于 OpenWrt `%s` 官方 ImageBuilder 组装，默认管理地址 `192.168.1.1`。" % version)
    a("")
    a("- 支持设备：NanoPi R2S / R2C / R3S / R4S、X86-64")
    a("- 固件为完整 SD 卡镜像：可直接用 balenaEtcher / Rufus(dd) 写卡；带 fwtool 元数据，已运行的系统上也可网页 sysupgrade")
    a("- **NanoPi R4S 1GB 已修复**：引导区使用支持多 DDR 类型的 U-Boot（1G 板走 DDR3 参数、4G 板走 LPDDR4），官方原版引导在 1G 板上无法开机")
    a("- 本说明与下方更新日志由 `Upstream-Sync` 工作流自动生成，手工修改会被覆盖")
    a("")
    a("### 当前固件")
    a("")
    a("| 文件 | 大小 | 更新时间 (UTC+8) | SHA256 |")
    a("| :--- | ---: | :--- | :--- |")
    for x in assets:
        digest = (x.get("digest") or "").replace("sha256:", "") or "-"
        a("| [`%s`](%s) | %s | %s | `%s` |" % (
            x["name"], x["browser_download_url"], human(x["size"]),
            fmt_time(x.get("updated_at", "")), digest))
    a("")
    a("### 更新日志")
    a("")
    if entries:
        a(MARK_BEGIN)
        a(("\n%s\n" % ENTRY_SEP).join(entries))
        a(MARK_END)
    else:
        a(MARK_BEGIN)
        a(MARK_END)
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description="生成并写回 GitHub Release 说明")
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""), help="owner/name")
    ap.add_argument("--tag", required=True, help="Release tag（如 25.12.6）")
    ap.add_argument("--version", required=True, help="OpenWrt 版本，写进说明")
    ap.add_argument("--commit", required=True, help="本次构建的提交 SHA")
    ap.add_argument("--commits-file", default="", help="上游新增提交列表（markdown 行），为空表示本次没有上游更新")
    ap.add_argument("--time", default="", help="日志时间戳（UTC+8，YYYY-MM-DD HH:MM），默认当前时间；仅回填历史时用")
    ap.add_argument("--dry-run", action="store_true", help="只打印生成的说明，不写回")
    args = ap.parse_args()

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("ERROR: 需要 GH_TOKEN 或 GITHUB_TOKEN")
    if not args.repo:
        sys.exit("ERROR: 需要 --repo 或 GITHUB_REPOSITORY")

    rel = api("GET", "/repos/%s/releases/tags/%s" % (args.repo, args.tag), token)
    assets = api("GET", "/repos/%s/releases/%d/assets?per_page=100" % (args.repo, rel["id"]), token)

    # 只列本仓库产出的 YAOF-* 资产；GC404 等历史手工包保持原样
    assets = [x for x in assets if x["name"].startswith("YAOF-")]
    assets.sort(key=lambda x: (x.get("updated_at") or "", x["name"]), reverse=True)

    now = args.time.strip() or datetime.now(TZ8).strftime("%Y-%m-%d %H:%M")
    short = args.commit[:7]

    commits = ""
    if args.commits_file and os.path.isfile(args.commits_file):
        commits = open(args.commits_file, encoding="utf-8").read().strip()

    if commits:
        n = len([l for l in commits.splitlines() if l.strip().startswith("-")])
        body_lines = ["合并上游 %d 个提交：" % n, "", commits]
    else:
        body_lines = ["无上游新提交（手动 / 强制触发）。"]

    entry = "### %s (UTC+8) · OpenWrt %s · `%s`\n\n%s" % (now, args.version, short, "\n".join(body_lines))

    entries = parse_entries(rel.get("body") or "")
    log("已有 %d 条历史日志，当前固件 %d 个" % (len(entries), len(assets)))

    if add_entry(entries, entry, short):
        log("同一提交重复构建，刷新首条日志")
    entries = entries[:MAX_ENTRIES]

    body = compose(args.version, assets, entries)

    if args.dry_run:
        print(body)
        return

    api("PATCH", "/repos/%s/releases/%d" % (args.repo, rel["id"]), token, {"body": body})
    log("已写回 Release %s 说明（%d 条日志，%d 个资产）" % (args.tag, len(entries), len(assets)))


if __name__ == "__main__":
    main()
