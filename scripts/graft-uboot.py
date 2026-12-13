#!/usr/bin/env python3
"""
把带多 DDR 类型支持的 U-Boot 引导区写入 rockchip SD 系统镜像。

背景：OpenWrt 官方 uboot-rockchip 为 RK3399 只编译一套 rockchip,sdram-params
（见 package/boot/uboot-rockchip，25.12 用 U-Boot 2025.10），NanoPi R4S 1GB 版
用的是 DDR3，参数不匹配会在 TPL 阶段挂死、整机无输出。本脚本把已验证可启动的
引导区（idbloader + u-boot.itb）整段替换进去。

镜像结构（由 scripts/layout-probe.py 实测）：
    0x0000 - 0x8000      保留区（全零）
    0x8000 - 0x800000    idbloader：TPL(DDR 初始化) + SPL
    0x800000             u-boot.itb 起始（FIT, d00dfeed）
    ~0x916000            引导区结束，之后到 64MiB 为全零
    0x4000000            rootfs / squashfs 起始，不做改动

.gzip 尾部还挂着 OpenWrt 的 fwtool 元数据：
    8 字节 fwimage_header（version/flags 均为 0）
    N 字节 JSON（supported_devices / version）
    16 字节 fwimage_trailer（magic "FWx0"、crc32、type=1、size，大端）
crc32 只覆盖元数据自身、不覆盖固件，所以重新压缩后把这段原样拼回即可，
sysupgrade 网页升级依然认。

用法：
    python3 graft-uboot.py --image <firmware.img.gz> --blob <r4s-uboot.bin>
    python3 graft-uboot.py --image <firmware.img.gz> --verify-only
"""

import argparse
import gzip
import hashlib
import os
import struct
import sys
import tempfile
import zlib

DEFAULT_OFFSET = 0x8000
DEFAULT_BLOB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "boot", "r4s-uboot.bin")
CHUNK = 8 * 1024 * 1024
FWIMAGE_MAGIC = 0x46577830  # "FWx0"


def fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def log(msg):
    print("[graft] " + msg)


def decompress_first_member(path):
    """解压 gzip 首个成员，返回 (解压数据, 尾部未消费数据)。仅用于校验，不适合大镜像。"""
    d = zlib.decompressobj(31)
    raw = open(path, "rb").read()
    out = d.decompress(raw)
    out += d.flush()
    return out, d.unused_data


def parse_trailer(tail):
    """解析 fwtool 尾部元数据，返回 (json 文本, 是否合法)。"""
    if len(tail) < 16:
        return None, False
    trailer = tail[-16:]
    magic, _crc = struct.unpack(">II", trailer[0:8])
    typ = trailer[8]
    size = struct.unpack(">I", trailer[12:16])[0]
    if magic != FWIMAGE_MAGIC or typ != 1:
        return None, False
    if size > len(tail):
        return None, False
    payload = tail[len(tail) - size:]
    start = payload.find(b"{")
    if start < 0:
        return None, False
    return payload[start:].decode("utf-8", "replace").rstrip("\x00").split("\nFWx0")[0], True


def already_patched(image_path, blob, offset):
    """流式读取到引导区末尾，判断是否已经替换过（让脚本可重复执行）。"""
    end = offset + len(blob)
    d = zlib.decompressobj(31)
    got = bytearray()
    with open(image_path, "rb") as f:
        while len(got) < end:
            c = f.read(CHUNK)
            if not c:
                break
            got += d.decompress(c)
    region = bytes(got[offset:end])
    return len(region) == len(blob) and region == blob


def graft(image_path, blob_path, offset, marker):
    blob = open(blob_path, "rb").read()
    if not blob:
        fail("引导区文件为空: " + blob_path)
    blob_sha = hashlib.sha256(blob).hexdigest()
    log("引导区 %s (%d 字节, sha256 %s)" % (os.path.basename(blob_path), len(blob), blob_sha[:16] + "..."))
    if marker and marker.encode() not in blob:
        fail("引导区里找不到标记 %r，文件可能不对" % marker)
    if already_patched(image_path, blob, offset):
        log("镜像引导区已是目标内容，跳过（%s）" % os.path.basename(image_path))
        return

    work_dir = os.path.dirname(os.path.abspath(image_path))
    tmp_img = tempfile.NamedTemporaryFile(delete=False, dir=work_dir, suffix=".img.tmp")
    tmp_gz = tempfile.NamedTemporaryFile(delete=False, dir=work_dir, suffix=".img.gz.tmp")
    tmp_img.close()
    tmp_gz.close()

    try:
        # 1) 解压首个 gzip 成员，边解边把引导区替换掉
        d = zlib.decompressobj(31)
        written = 0
        patched = 0
        end = offset + len(blob)
        with open(image_path, "rb") as fi, open(tmp_img.name, "wb") as fo:
            while True:
                chunk = fi.read(CHUNK)
                if not chunk:
                    break
                buf = d.decompress(chunk)
                if not buf:
                    continue
                lo, hi = written, written + len(buf)
                if hi > offset and lo < end:
                    b = bytearray(buf)
                    # buf 内先与 [offset, end) 求交集，再换算成 blob 内的下标
                    s = max(offset, lo) - lo
                    e = min(end, hi) - lo
                    bstart = (lo + s) - offset
                    b[s:e] = blob[bstart:bstart + (e - s)]
                    buf = bytes(b)
                    patched += e - s
                fo.write(buf)
                written += len(buf)
            tail = d.unused_data
            rest = d.flush()
            if rest:
                fo.write(rest)
                written += len(rest)

        if written < end:
            fail("镜像太短（%d 字节），放不下引导区" % written)
        if patched != len(blob):
            fail("只替换了 %d/%d 字节，偏移量不对" % (patched, len(blob)))

        # 2) 记录替换后区域指纹
        with open(tmp_img.name, "rb") as f:
            f.seek(offset)
            got = f.read(len(blob))
        if got != blob:
            fail("写回校验失败，引导区内容与来源不一致")
        log("已替换 [0x%x, 0x%x)，镜像解压后 %d 字节" % (offset, end, written))

        # 3) 重新压缩，并把 fwtool 元数据原样拼回
        with open(tmp_img.name, "rb") as fi, open(tmp_gz.name, "wb") as fo:
            gz = gzip.GzipFile(fileobj=fo, mode="wb", compresslevel=6, mtime=0)
            while True:
                chunk = fi.read(CHUNK)
                if not chunk:
                    break
                gz.write(chunk)
            gz.close()
            if tail:
                fo.write(tail)

        js, ok = parse_trailer(tail)
        if tail and not ok:
            fail("尾部元数据解析失败，拒绝覆盖输出")
        log("元数据尾部 %d 字节已原样保留%s" % (len(tail), "" if not ok else "（设备: %s）" % (
            "friendlyarm,nanopi-r4s" if "nanopi-r4s" in (js or "") else "未知")))

        mode = os.stat(image_path).st_mode
        os.replace(tmp_gz.name, image_path)
        os.chmod(image_path, mode)
        log("输出 %s (%d 字节)" % (image_path, os.path.getsize(image_path)))
    finally:
        for p in (tmp_img.name, tmp_gz.name):
            if os.path.exists(p):
                os.unlink(p)


def verify(image_path, blob_path, offset, marker):
    data, tail = decompress_first_member(image_path)
    ok = True
    if blob_path:
        blob = open(blob_path, "rb").read()
        region = data[offset:offset + len(blob)]
        same = region == blob
        log("引导区与来源一致: %s" % same)
        ok &= same
    for m in filter(None, [marker or "", "lpddr4-100"]):
        hit = m.encode() in data[:offset + (1 << 20)]
        log("含标记 %-12s: %s" % (m, hit))
        ok &= hit
    js, valid = parse_trailer(tail)
    log("fwtool 元数据: %s (%d 字节)" % ("有效" if valid else "缺失/无效", len(tail)))
    if valid:
        log("  " + (js or "").replace("\n", " ")[:160])
    log("squashfs 魔数位置: 0x%x" % data.find(b"hsqs", 0, len(data) // 4))
    return 0 if (ok and valid) else 1


def main():
    ap = argparse.ArgumentParser(description="给 rockchip SD 镜像替换 U-Boot 引导区（保留 fwtool 元数据）")
    ap.add_argument("--image", required=True, help="待处理的 .img.gz")
    ap.add_argument("--blob", default=DEFAULT_BLOB, help="引导区二进制（默认 boot/r4s-uboot.bin）")
    ap.add_argument("--offset", default=hex(DEFAULT_OFFSET), help="写入偏移，默认 0x8000")
    ap.add_argument("--marker", default="ddr3-1866", help="引导区必须包含的标记串")
    ap.add_argument("--verify-only", action="store_true", help="只校验，不修改")
    args = ap.parse_args()

    if not os.path.isfile(args.image):
        fail("找不到镜像: " + args.image)
    offset = int(args.offset, 0)

    if args.verify_only:
        sys.exit(verify(args.image, args.blob if os.path.isfile(args.blob) else None, offset, args.marker))

    if not os.path.isfile(args.blob):
        fail("找不到引导区文件: " + args.blob)
    graft(args.image, args.blob, offset, args.marker)


if __name__ == "__main__":
    main()
