<p align="center">
<img width="768" src="https://raw.githubusercontent.com/QiuSimons/Others/master/YAOF.png" >
</p>
<p align="center">
<img src="https://github.com/Tired-Fox/cargors/raw/aabd34c/assets/badges/built_with_love.svg">
<p>
<p align="center">
<img alt="GitHub All Releases" src="https://img.shields.io/github/downloads/QiuSimons/YAOF/total?style=for-the-badge">
<img alt="GitHub" src="https://img.shields.io/github/license/QiuSimons/YAOF?style=for-the-badge">
<p>
<p align="center">
<img src="https://github.com/QiuSimons/YAOF/workflows/R2C-OpenWrt/badge.svg">
<img src="https://github.com/QiuSimons/YAOF/workflows/R2S-OpenWrt/badge.svg">
<img src="https://github.com/QiuSimons/YAOF/workflows/R3S-OpenWrt/badge.svg">
<img src="https://github.com/QiuSimons/YAOF/workflows/R4S-OpenWrt/badge.svg">
<img src="https://github.com/QiuSimons/YAOF/workflows/X86-OpenWrt/badge.svg">
<p>

<h1 align="center">请勿用于商业用途!!!</h1>

### 特性

- 基于 OpenWrt 官方 ImageBuilder 与 [OpenWrt-Add](https://github.com/QiuSimons/OpenWrt-Add) 预编译 APK 签名源组装，默认管理地址 192.168.1.1
- 纯 JS 现代 LuCI 界面，彻底淘汰老旧 Lua CBI 与 luci-compat
- 首次开机动态初始化中文环境、国内 NTP、国内软件源镜像及 Vantage 现代主题与实时网络仪表盘
- 插件包含：HomeProxy、Nikki、Honk / dae (基于 eBPF 的透明代理)、FlowCone (基于 eBPF 的 FullCone NAT)、WireGuard、ZeroTier、SQM (CAKE / FQ_Codel)、NATMap-T、Bandix (实时流量监控)、AP-Modem、ARP 绑定、AirConnect、DDNS、UPnP、3cat
- 底层优化：集成 BBR 拥塞控制，网卡上线自适应拉满 RX/TX Ring Buffer
- 支持 iOS / Android 手机 USB 共享网络 (RNDIS / CDC-Ether / usbmuxd 随身 WiFi)
- X86: 覆盖 Intel、Realtek 2.5G、Mellanox 10G/25G、VirtIO/VMXNet3 虚拟化网卡及 Intel 核显 (i915 DRM)
- NanoPi 系列：支持 R2S / R2C / R3S / R4S，适配 PWM 温控风扇驱动
- 如有任何问题，请先尝试 ssh 进入后台，输入 fuck 后回车，等待机器重启后确认问题是否已经解决

### 硬件支持与 Profile

| 设备型号 | 架构 Target/Subtarget | 官方 Profile 名 | 固件输出标识 |
| :--- | :--- | :--- | :--- |
| **X86** | `x86/64` | `generic` | `YAOF-x86-64-...` |
| **NanoPi R2S** | `rockchip/armv8` | `friendlyarm_nanopi-r2s` | `YAOF-nanopi-r2s-...` |
| **NanoPi R2C** | `rockchip/armv8` | `friendlyarm_nanopi-r2c` | `YAOF-nanopi-r2c-...` |
| **NanoPi R3S** | `rockchip/armv8` | `friendlyarm_nanopi-r3s` | `YAOF-nanopi-r3s-...` |
| **NanoPi R4S** | `rockchip/armv8` | `friendlyarm_nanopi-r4s` | `YAOF-nanopi-r4s-...` |

### R4S 1GB 引导修复

官方 `uboot-rockchip` 给 RK3399 只编一套 `rockchip,sdram-params`，NanoPi R4S 1GB 版用的是 DDR3，参数不匹配会在 TPL 阶段挂死、整机无任何输出（4GB 版是 LPDDR4，正常）。

本仓库在组装 R4S 固件后，用 `boot/r4s-uboot.bin` 覆盖 SD 镜像 `0x8000`–`0x916000` 的引导区（idbloader + u-boot.itb），这段带多 DDR 类型支持：TPL 读 GPIO4_D0/D1 + ADC_IN4 解出 PCB 版本，1GB 走 `ddr3-1866`、4GB 走 `lpddr4-100`，两个版本都能启动。只用 U-Boot 2025.10 源码加三个补丁，`bootcmd` 仍是官方的 `bootflow`，不影响其它机型。

- `scripts/graft-uboot.py` 负责替换：流式解压 → 写引导区 → 重新压缩 → **把 282 字节 fwtool 元数据原样拼回**，所以网页 sysupgrade 依然可用
- 处理是幂等的，重复执行会跳过；`--verify-only` 可单独校验
- 想退回官方引导：`GRAFT_UBOOT=0 ./scripts/build.sh rockchip armv8 friendlyarm_nanopi-r4s packages.rockchip`
- 来源、SHA256、补丁清单与实机验证记录见 [`boot/MANIFEST.md`](boot/MANIFEST.md)

### 上游自动同步

`.github/workflows/Upstream-Sync.yml` 每天北京时间 09:37 检查 `QiuSimons/YAOF` 的 `25.12` 分支：

1. 有新提交就**合并**（`git merge`，绝不 `reset`／强推），合并后推送本分支
2. 只有文档 / CI 改动（`*.md`、`LICENSE`、`.gitignore`、`.github/`）时跳过编译，避免无意义的全平台重建
3. 需要编译时调用 `OpenWrt-Matrix`，并把**合并后的提交**通过 `ref` 传入——否则复用工作流会用触发事件的旧 SHA，编译出来的还是旧代码
4. Release 用同一套 `tag` 覆盖发布（`publish: true`，定时事件的 `event_name` 是 `schedule`，不加这个开关不会发布）
5. 发布后清理同 Release 内该平台的旧日期资产：资产名带日期，`replacesArtifacts` 只替换同名项，不清理会一次次堆积；每个平台按"前缀 + 日期"只保留最新 `KEEP_RELEASE_ASSETS`（默认 2）个日期，含该日期的全部文件系统变体。`R4S-GC404-*` 这类历史资产不匹配前缀，不受影响
6. 编译成功后 `notes` 任务调用 `scripts/release-notes.py` 重写 Release 说明：顶部是当前全部 `YAOF-*` 固件（大小、时间、SHA256，取资产 digest），下方「更新日志」按时间倒序累计每次同步进来的上游提交（最多 8 条；同一提交重复构建只刷新首条）。整段正文每次重写，手工改会被覆盖

**冲突就整体放弃**：`merge --abort` 后任务失败并告警，分支保持原样。这是刻意设计的——2026-10 那次分支被强推覆盖、19 个提交全丢的教训。

### 构建缓存与清理

- GitHub Actions 缓存官方 ImageBuilder 原始压缩包，以运行环境、Target/Subtarget 和完整 OpenWrt 版本精确匹配；R2S / R2C / R3S / R4S 共用 `rockchip/armv8` 缓存，X86 使用独立缓存。首次下载成功后立即保存，后续固件组装失败也可复用。首次并行构建仍可能各自下载，共用缓存从后续运行开始生效。
- 每轮构建结束后，按 Git ref（分支或标签）和平台仅保留最近创建的一份 IB 缓存，自动删除同组旧缓存；“最新”按缓存创建时间判断，不比较 OpenWrt 版本号。每周一北京时间 09:01 的 Cleaning 流程也会执行，可手动运行 Cleaning 触发。只清理本项目 `ib-v1-` 前缀下已支持平台的缓存。
- 本地运行也会复用 `.cache/imagebuilder/` 中的压缩包，可通过 `IB_CACHE_DIR` 指定目录；本地缓存不自动清理。每个 Profile 独立解压，避免混入其他设备的构建结果。软件包、软件源索引、宿主机 APT 和已解压构建目录未配置 Actions 缓存。
- 其他保留策略：固件 Artifact 上传时保留 7 天；每周清理超过 3 天的 Artifact（保留最近 3 份）、超过 3 天的工作流记录，Release 保留最近 20 份并清理对应旧标签。

### 固件下载

- 选择自己设备对应的固件下载：[Releases](https://github.com/QiuSimons/YAOF/releases)

### 鸣谢

|               [ImmortalWrt](https://github.com/immortalwrt)               |              [coolsnowwolf](https://github.com/coolsnowwolf)              |                    [Lienol](https://github.com/Lienol)                    |
| :-----------------------------------------------------------------------: | :-----------------------------------------------------------------------: | :-----------------------------------------------------------------------: |
| <img width="60" src="https://avatars.githubusercontent.com/u/53193414"/>  | <img width="60" src="https://avatars.githubusercontent.com/u/31687149" /> | <img width="60" src="https://avatars.githubusercontent.com/u/23146169" /> |
|            [NoTengoBattery](https://github.com/NoTengoBattery)            |                    [tty228](https://github.com/tty228)                    |                  [destan19](https://github.com/destan19)                  |
| <img width="60" src="https://avatars.githubusercontent.com/u/11285513" /> | <img width="60" src="https://avatars.githubusercontent.com/u/33397881" /> | <img width="60" src="https://avatars.githubusercontent.com/u/3950091" />  |
|                 [jerrykuku](https://github.com/jerrykuku)                 |                    [lisaac](https://github.com/lisaac)                    |             [rufengsuixing](https://github.com/rufengsuixing)             |
| <img width="60" src="https://avatars.githubusercontent.com/u/9485680" />  | <img width="60" src="https://avatars.githubusercontent.com/u/3320969" />  | <img width="60" src="https://avatars.githubusercontent.com/u/22387141" /> |
|                     [ElonH](https://github.com/ElonH)                     |                   [NateLol](https://github.com/NateLol)                   |                   [kiddin9](https://github.com/kiddin9)                   |
| <img width="60" src="https://avatars.githubusercontent.com/u/32666230" /> | <img width="60" src="https://avatars.githubusercontent.com/u/5166306" />  | <img width="60" src="https://avatars.githubusercontent.com/u/48883331" /> |
|              [AmadeusGhost](https://github.com/AmadeusGhost)              |                [1715173329](https://github.com/1715173329)                |                 [vernesong](https://github.com/vernesong)                 |
| <img width="60" src="https://avatars.githubusercontent.com/u/42570690" /> | <img width="60" src="https://avatars.githubusercontent.com/u/22235437" /> | <img width="60" src="https://avatars.githubusercontent.com/u/42875168" /> |
