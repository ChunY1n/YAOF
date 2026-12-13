# boot/r4s-uboot.bin —— NanoPi R4S 引导区

`scripts/build.sh` 在组装 `friendlyarm_nanopi-r4s` 固件时，会把这段二进制写到
SD 镜像的 `0x8000` 偏移处，然后用 `scripts/graft-uboot.py` 重新压缩并保留
fwtool 元数据。**其它机型不受影响。**

## 为什么需要它

OpenWrt 官方的 `package/boot/uboot-rockchip`（25.12 用 U-Boot 2025.10）给 RK3399
只编译一套 `rockchip,sdram-params`。NanoPi R4S 有两个内存版本：

| PCB revision | 版本 | 内存 | 官方 U-Boot |
| :--- | :--- | :--- | :--- |
| `0x09` | R4S 1GB | DDR3-1866 | ❌ TPL 阶段挂死，整机无输出 |
| `0x0A` | R4S 4GB | LPDDR4-100 | ✅ 正常 |

本二进制用的是带多 DDR 类型支持的那套补丁，TPL 会先读 GPIO4_D0/D1（配合 ADC_IN4）
解出 PCB 版本号，再按名字挑 `ddr3-1866` 或 `lpddr4-100` 参数，两个版本都能启动。

## 文件信息

| 项 | 值 |
| :--- | :--- |
| 大小 | 9,494,528 字节 |
| SHA256 | `a1115862c85a38f555ad4c1a16646393360224c80c80e5ac7880b42b5bdd6665` |
| 覆盖范围 | 镜像 `0x8000` – `0x916000` |
| U-Boot 版本 | `U-Boot 2025.10-OpenWrt-r33311-981c978eff (Oct 17 2026)` |
| 引导方式 | `bootcmd=bootflow`（与官方一致，未改动） |

内部布局：

```
+0x000000  idbloader：TPL(DDR 初始化) + SPL          ← 多 DDR 参数在 TPL 的 DTB 里
+0x7f8000  u-boot.itb 起始（FIT，魔数 d00dfeed）
+0x91305a  引导区最后一个非零字节
```

## 来源与许可

取自 [anaelorlinski/OpenWrt-NanoPi-R2S-R4S-Builds](https://github.com/anaelorlinski/OpenWrt-NanoPi-R2S-R4S-Builds)
的发布产物 `OpenWrt-AO-NanoPiR4S-mini-25.12-20261020-squashfs.img.gz`（该项目的
`openwrt-25.12` 分支声明支持 `R4S(1Gb & 4Gb)`），从镜像 `0x8000`–`0x916000` 原样截取。

相对官方多出的补丁（均在该项目 `openwrt-25.12/patches/package/uboot-rockchip/patches/`）：

- `309-ram-rk3399-Add-support-for-multiple-DDR-types-v2.patch`：sdram 参数改为按名字的子节点，运行时按 dramtype 选 ops（FriendlyElec Jensen Huang，ported to U-Boot 2025.10）
- `310-rockchip-rk3399-split-nanopi-r4s-out-of-evb_rk3399.patch`：新增 `board/friendlyarm/nanopi4/hwrev.c`，GPIO/ADC 读 PCB 版本 → 返回 DDR 类型
- `301` / `302`：SPL 关 HS 模式

U-Boot 本体为 GPL-2.0，源码取自 OpenWrt `openwrt-25.12` 的 U-Boot 2025.10 加上上述补丁。

## 验证记录

- 2026-12-13：把该引导区写入 `YAOF-nanopi-r4s-25.12.6-2026-11-28-squashfs-sysupgrade`，
  刷入 NanoPi R4S **1GB** 实机，**正常启动**（此前官方引导在该机上完全无输出）。
- 同一产物用 `scripts/graft-uboot.py` 重新生成，解压后的镜像内容与实机验证过的镜像
  **逐字节一致**，且保留了 282 字节 fwtool 元数据（网页 sysupgrade 可用）。

## 什么时候需要更新

- OpenWrt 大版本升级、U-Boot 主版本变化时，建议按上面的来源重新截取一次并复测。
- 只需要 R4S 一个机型；R2S / R2C / R3S 是 RK3328 平台，无此问题，保持官方引导。
- 临时想退回官方引导：`GRAFT_UBOOT=0 ./scripts/build.sh rockchip armv8 friendlyarm_nanopi-r4s packages.rockchip`
