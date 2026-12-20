# P1 离线记录与恢复前提

## 已有基线复用测试

使用已分步编译的 GS7 标准版 GPL 卷，中心提交 [c1907f9](https://github.com/ZhiIsland/gs7-center/tree/c1907f9a66efda8b3706a0df4bfac55bdcb83640)，中心开发版本 0.1.0-dev。下列散列用于辨认本次样本。生成时间可能影响下一次结果。

| 对象 | SHA-256 |
|---|---|
| 原厂源码编译的基线镜像 | `f76dcde5210adc68449bb9b0cd7df52acad310a3806524c291787c52fed7b8dc` |
| 改版构建脚本 | `f596618f8dfca48eb9e952bf0ad5e2ae4e86963f39a5258b7f7cd23ad0764f4c` |
| 改版离线样本 | `bf640c6508659fbfa44cb5cf63c28bcf06284b6502b330c69814e7790612080f` |

镜像头 CRC、FIT 散列、内核和设备树比对通过。根文件系统差异限定为 httpd、软件中心页、菜单、样式、图标目录和六枚图标。镜像比当前检查采用的 linux 卷上限小 4,530,528 字节，这个差值不能当成 JFFS 可用空间。原厂编译仍有警告，早期基线构建曾续编，缺少厂商 checkjffs.py、checktmpfs.py 的验证。后续独立构建结果见下文。

## 进入设备测试前

1. 核实测试设备确为标准版，取得适配的原厂恢复文件、完整性信息和该型号的厂商恢复说明。记录升级接受规则和无法回退的风险。
2. 使用独立测试网络和备用接入，妥善备份配置。在可恢复测试机演练原厂恢复，检查登录、WAN、DHCP、无线与配置。私密材料不得提交。
3. 恢复路径或设备型号未确定时只做离线验证。尚未完成演练，没有证据表明改版镜像可直接升级。涉及刷写或中断网络须另行明确授权。
4. 后续按[待实机验证](https://github.com/ZhiIsland/gs7-center/blob/main/handbook/planning/pending-manual-tests.md)逐项记录，失败时保留脱敏日志并暂停下一阶段。

## 组件复核

上述样本对应固件仓提交 93c4be7。使用 tests/compare_builds.py 对该基线和离线样本复查，变化的 FIT 组件仅有 rootfs。新增 8 条路径，删除 0 条，3 个文件内容改变，属主或权限改变 0 条。另有 3 个目录仅时间戳不同。两个本地镜像的尾部信息一致。该比较不包含[华硕发布的官方升级包](recovery.md)。

## P1-03 原厂恢复文件核验

2026-12-19 在临时目录下载[官方恢复材料](recovery.md)，使用 `tools/check_recovery.py` 实测。两个 ZIP 和固件 ZIP 内的 TRX 均匹配。另以 `--trx` 检查解压副本，通过后修改副本一个字节，工具按预期拒绝。所有临时文件已清理。没有运行救援程序、上传镜像或操作设备。

`python3 -B tools/test_check_recovery.py` 的六组本地测试通过，覆盖文档与固定值一致性、正常输入、压缩包损坏、内部条目异常、同名本地构建及非普通文件。CI 只采用文档和合成样本，实际运行结果以对应提交的工作流为准。升级接受性、降级限制和故障恢复仍需确认。

## P1-02 独立构建

固件 f9170a0 固定中心 c1907f9。本地从空源码卷复用工具镜像，完成原厂基线、中心集成和两组差异对比，基线 SHA-256 为 `4ba9a9ad5bd6f2a550e5b0d47ed104ac83590dc54814f2b5cc82de7ebb616293`，集成样本为 `ca72c87dbeccb96e894e72e6ce4ff5f7daee5ad0562362d2c88aabe723afa66d`。两份基线与两份集成样本分别比较，内核和根文件系统存在差异。两组的 17 条内容变化路径相同，详见[分类报告](baseline-differences.md)。

[云端第二次构建](https://github.com/ZhiIsland/gs7-firmware/actions/runs/50503831042) 在标准 x64 运行器通过，包含工具准备和下载的基线阶段为 40 分 19 秒，固定中心集成校验为 27 秒。云端只保留摘要，未做跨主机逐文件比对。

## GitHub Actions 整机构建

在公开仓库的 [GS7 baseline benchmark](https://github.com/ZhiIsland/gs7-firmware/actions/workflows/baseline.yml) 选择 main 手动运行。标准 Ubuntu 24.04 x64 运行器直接执行 SDK 工具。脚本只在本次运行的副本里把两个 Docker CPU 上限改为 4 核，复用原有下载校验、空卷编译、固定子模块集成和镜像检查。首段计时包含下载及工具镜像准备。单次运行上限 350 分钟，磁盘可用不足 11 GiB 时提前退出。厂商下载、镜像源与实际磁盘余量都可能影响结果。

任务没有发布或上传步骤，详细编译日志、源包和离线样本留在临时运行器。公开摘要记录耗时和成功阶段的 SHA-256。此流程用于独立验证，不能替代逐文件差异检查或实机验收。

[首次云端试跑](https://github.com/ZhiIsland/gs7-firmware/actions/runs/50497873044)的下载、工具准备、基线编译及校验耗时 42 分 54 秒，随后集成失败。退出码未给出具体原因。Linux 隔离复测确认，运行器创建的 0700 暂存目录会拒绝不同 UID 的构建用户和已移除特权的检查用户写入。手动任务现只对运行器脚本副本添加暂存目录组权限和容器附加组，先验证两种身份可写，再启动编译。失败时输出容器步骤数及有限错误类别。

## 设备插件 SDK v1 集成

[固件 61369cc](https://github.com/ZhiIsland/gs7-firmware/commit/61369cc) 固定[中心 0550e30](https://github.com/ZhiIsland/gs7-center/commit/0550e30)，使用上文 P1-02 空源码卷生成的 58624 基线。本地集成镜像 SHA-256 为 `94c62d798fa1f428f8981124ca7b739329e446884132e85670213114eb5e935a`。用 `tests/compare_builds.py` 比较同一次基线和集成镜像，内核、设备树、尾部一致，根文件系统新增 8 条路径，修改 httpd、菜单和样式，未删除文件或更改既有权限和属主。另有 3 个目录只改变了时间戳。

镜像比构建检查使用的 linux 卷上限小 4,525,536 字节。此处只记录本地离线结果。[云端任务](https://github.com/ZhiIsland/gs7-firmware/actions/runs/50563567803) 已独立构建通过，任务用时 46 分 9 秒。按 GitHub 步骤时间，下载及原厂基线编译用时 45 分 31 秒，集成与镜像校验用时 31 秒。该次任务固定中心 0550e30，不覆盖下文后续提交，也未做跨主机逐文件对比。实机启动、文件系统写入和恢复仍须单独验证。

## 内存诊断升级与回退

[固件 4a75a44](https://github.com/ZhiIsland/gs7-firmware/commit/4a75a44) 固定[中心 dba73d8](https://github.com/ZhiIsland/gs7-center/commit/dba73d8)。仅更新中心指针及快速检查时，[固件检查](https://github.com/ZhiIsland/gs7-firmware/actions/runs/50564463740) 用时 11 秒，未触发新一轮整机编译。复用 P1-02 的 58624 基线，本地执行 `bash build.sh` 用时 51.855 秒，包含接口构建、重新打包和镜像检查。耗时为单次记录。

本地样本 SHA-256 为 `45be66affa072808ec0eba0469a444cc4aaee0c8f50ba267cdb7ca89ec431db6`，比 linux 卷上限小 4,523,816 字节。对照原厂基线，仅根文件系统组件发生变化，新增 8 条路径，修改 httpd、菜单和样式，未删除文件或改变既有权限和属主。打包导出的管理页面通过模拟后台测试，ARM64 隔离测试通过安装 1.0、升级 1.1、运行、回退和卸载。尚未实机刷写或验证断电恢复。

## P4-03 写入状态确认

[固件 b9e2826](https://github.com/ZhiIsland/gs7-firmware/commit/b9e2826) 固定[中心 cd7279e](https://github.com/ZhiIsland/gs7-center/commit/cd7279e)。复用 P1-02 的 58624 基线，打包耗时 54.645 秒，样本 SHA-256 为 `416c82d2982ec5e14e7d7541b1ccbacbc24d21e0e3850a8b86366bef560cafe0`。对照上一节的集成样本，仅根文件系统中的 `www/GS7_Center.asp` 内容不同，另有 6 条路径仅时间戳变化。没有增删路径或改变权限与属主。

打包页面通过模拟后台回归，覆盖升级和回退成功但应答丢失的情况。进程退出测试覆盖两个方向各 7 处中断。尚未验证真实断电、JFFS 持久性或路由器启动。

## P3-02 诊断子进程限制

[固件 c12b934](https://github.com/ZhiIsland/gs7-firmware/commit/c12b934) 固定[中心 610db58](https://github.com/ZhiIsland/gs7-center/commit/610db58)，复用 P1-02 的 58624 基线。打包耗时 50.473 秒，样本 SHA-256 为 `e0261834900190a8833c40d59f02d5d5e5c9c787553e0439779d3982f6fb9377`。与上一节样本比较，只有根文件系统中的 `usr/sbin/httpd` 内容变化，另有 6 条路径只改变了时间戳，未增删文件或改变权限与属主。构建检查确认直接动态依赖名称与基线一致。

Linux 诊断子进程增加 no_new_privs 和资源上限。目标 SDK 和原生 ARM64 接口回归通过，[中心检查](https://github.com/ZhiIsland/gs7-center/actions/runs/50565410321)通过。异步任务、外置卷探测和 DDNS 回调恢复只做了独立测试，均未随此次打包接入设备。原厂管理请求仍同步等待诊断。实机负载、登录会话和故障恢复待测。组合分发边界见[许可核对](distribution-review.md)。

## P3-03 异步内存诊断

[固件 1571a82](https://github.com/ZhiIsland/gs7-firmware/commit/1571a82) 固定[中心 8796a74](https://github.com/ZhiIsland/gs7-center/commit/8796a74)。复用 P1-02 的 58624 基线，打包耗时 51.679 秒。样本 SHA-256 为 `fcc5fa6a4220ccec6705e2e4ae7adc5ab4466dcd99caa4a33ee81921188891b2`。对照上一节样本，只有根文件系统中 `usr/sbin/httpd` 和 `www/GS7_Center.asp` 内容变化，5 条路径只改变时间戳，无路径增删、权限或属主变化。内核与设备树不变。

- [原生 x86 和 ARM64 CI](https://github.com/ZhiIsland/gs7-center/actions/runs/50566781857) 检查跨进程提交与查询、执行失败后重试、任务过期、错误编号、互斥和不安全路径。本机 x86 模拟执行环境的同步与异步测试失败，未确认模拟环境的差异来源。
- 打包导出的页面在 Chrome 中通过模拟响应测试，包括超时、关闭窗口、迟到的结果和旧接口兼容。另用隔离传输将页面请求转交 SDK 编译的 ARM64 接口，1.0 和 1.1 两次渲染的四个内存数值均与接口返回一致，随后卸载成功。
- 用原厂构建目录中的 BusyBox 和运行库执行两版诊断，验证从 root 降权后的读取。单独在不具备切换身份能力的 root 容器中确认诊断失败，没有继续以 root 运行脚本。
- 测试用独立入口调用处理函数，模拟传输不经过实际 httpd。原厂认证、信号回收、路由器负载和真实 JFFS 仍待 M03 与 M05 验收。

## P5-03 市场压缩包与 P7-06 离线准备

[固件 c456f88](https://github.com/ZhiIsland/gs7-firmware/commit/c456f88) 固定[中心 b84ff7c](https://github.com/ZhiIsland/gs7-center/commit/b84ff7c)。复用 P1-02 基线 `4ba9a9ad5bd6f2a550e5b0d47ed104ac83590dc54814f2b5cc82de7ebb616293`，本地增量打包约 49 秒，样本 SHA-256 为 `f40d673b55989936926ea1f095e010372b5210292449f68850d82bd710efbd22`。相比中心 8796a74，内核和设备树一致，根文件系统新增 `usr/sbin/gs7-ddns-install`，修改 `usr/sbin/httpd` 和 `www/GS7_Center.asp`，五处仅时间戳变化。无删除，原有文件权限和属主不变。

- [中心双架构检查](https://github.com/ZhiIsland/gs7-center/actions/runs/50574223159)和[静态站部署](https://github.com/ZhiIsland/gs7-center/actions/runs/50574222011)通过。Chrome 实际下载两个设备包和三个面板包并比对内容，校验文件时没有网络请求。
- 用镜像导出的管理页导入从线上下载的内存诊断压缩包，经隔离传输连接 SDK 编译的 ARM64 接口，完成安装、运行、升级、再次运行和卸载。模拟后台另测损坏包、回退、面板导入导出和窄屏。使用原厂 BusyBox 和运行库验证两版诊断。
- DDNS-Go 只包含自研离线安装工具和安装前检查，未捆绑上游客户端。已在隔离环境测试文件准备、暂存和故障处理。未验证真实路由器上的引导、登录、JFFS、安装、服务运行或 DNS 更新。

## P7-07 DDNS-Go 整包与暂存复核

[固件 809d5d8](https://github.com/ZhiIsland/gs7-firmware/commit/809d5d8) 固定[中心 71d37f7](https://github.com/ZhiIsland/gs7-center/commit/71d37f7)。复用上一节同一基线，增量打包约 48 秒。样本 SHA-256 为 `570f94bf11984634894878526793900ab674f2cb383ff8a1ac314fb653782ebd`。与上一节相比仅安装工具和管理页内容发生变化，六处仅时间戳变化，内核、设备树、路径、权限和属主不变。

[中心检查](https://github.com/ZhiIsland/gs7-center/actions/runs/50574756403)和[市场部署](https://github.com/ZhiIsland/gs7-center/actions/runs/50574755354)通过。线上市场和镜像导出的管理页在浏览器中验证 Linux ARM64 官方压缩包，拒绝大小异常及同长度损坏样本，校验过程中没有上传。

复测原厂运行库时，设置 GS7_VOLUME 指向已构建的基线卷，执行 `bash tests/stock_ddns.sh /absolute/path/ddns-go_6.18.2_linux_arm64.tar.gz /absolute/path/checksums.txt`。脚本使用本地工具链和原厂运行库，在断网 ARM64 容器中用临时目录编译并验证暂存、只读复核、移除和缺失状态。临时目录替代了生产 UBIFS，未执行上游客户端。路由器启动、实际存储、常驻服务和域名更新未测。

## P6-06、P7-08、P9-01 外置工具、动态解析与紧凑布局

[固件 ce3d734](https://github.com/ZhiIsland/gs7-firmware/commit/ce3d734) 固定[中心 480ed6f](https://github.com/ZhiIsland/gs7-center/commit/480ed6f)。输入的 58624 本地基线 SHA-256 为 `4ba9a9ad5bd6f2a550e5b0d47ed104ac83590dc54814f2b5cc82de7ebb616293`。下表仅用于辨认离线样本。

| 布局 | 打包用时 | 字节 | SHA-256 |
|---|---:|---:|---|
| standard | 63 s | 67,873,404 | `cdb9b6422fda8598bc559b866fa337d33159f1e6366eab0620060a9345b95638` |
| compact | 62 s | 67,713,268 | `37d6ea309a90a47a457033e9852d2949c8f4b65c5849653d3e3067e1143edecc` |

- 比上一版增加 `usr/sbin/gs7-volume`，更新管理页、httpd 和专用 DDNS-Go 工具。没有删除文件。两种布局之间内核、设备树及尾部一致。紧凑布局回读核对 3,160 条路径，两个独立镜像的文件内容、类型、权限、属主无差异，九处仅修改时间变化。缩小 160,136 字节，未证明运行速度变化。
- [中心 CI](https://github.com/ZhiIsland/gs7-center/actions/runs/50576324767) 与[市场部署](https://github.com/ZhiIsland/gs7-center/actions/runs/50576323657)通过。用标准版导出页面验证模拟 HTTPS 表单和启停状态，另经隔离传输检查内存诊断。断网 ARM64 容器运行原版 Linux 客户端并向本地模拟服务发送两家服务商的新增和修改请求，确认状态分类和时间。已用原厂动态库验证临时目录安装、只读复核与移除。
- USB 目录和交换文件在容器模拟卷中测试，交换系统调用使用替身。未接入物理 U 盘，未启用真实交换区。没有实机刷写、设备启动、原厂登录链、真实 DNS 传播、转发性能或恢复演练证据。见[验收表](acceptance.md)。

## P6-06、P7-09 在 ARM64 虚拟机验证存储和停止顺序

上次中心 480ed6f 在虚拟机中偶发停止后立即清除配置返回 busy。监管进程当时已经结束客户端，但在发送停止确认之后才随进程退出释放共享锁。[中心 65e5cbf](https://github.com/ZhiIsland/gs7-center/commit/65e5cbf) 改为先回收客户端、解锁、关闭控制监听，再确认停止。[固件 2015159](https://github.com/ZhiIsland/gs7-firmware/commit/2015159) 使用相同的 58624 基线。该问题与压缩布局无关。

在本地 ARM64 Docker 环境中准备好构建用的 `gs7-58624:audit` 镜像。首次构建测试环境需要下载 Alpine 软件包，测试过程禁网。仅使用可信的本地构建及单独记录的 SHA-256。省略 GS7_DDNS_ARCHIVE 时跳过客户端部分。

```sh
docker build -t gs7-usb-check:arm64 - < tests/usb_vm.Dockerfile
GS7_DDNS_ARCHIVE=/absolute/path/ddns-go_6.18.2_linux_arm64.tar.gz \
  bash tests/usb_vm.sh /absolute/path/sample.trx "$EXPECTED_SHA256"
```

脚本从已核对的 TRX 提取两个工具及运行库，使用 QEMU 虚拟机内的临时 MTD、UBIFS 和 USB 存储。无需特权容器，不透传物理磁盘。成功时显示 GS7_VM_PASS。CI 只检查脚本和辅助程序语法。

- DDNS-Go 使用已固定摘要的上游程序、虚构令牌和无效域名。检查安装、配置、卸载并重新挂载 UBIFS 后复核，连续三轮启动、检查无 TCP 监听、拒绝运行中删除、停止后立即清除，最后移除程序。
- USB 目录测试覆盖只读卷、错误卷标识、非空保护、卸载和失去设备。交换文件为 16 MiB，验证活动时拒绝删除，核对换页计数、块设备读写和 4 MiB 数据内容。先停用并删除交换文件，再模拟设备离线。
- 来宾使用 Alpine Linux 6.12 和虚拟硬件，未引导 GS7 的 5.4 内核，未验证实机闪存、真实 DNS、断电、恢复或网络性能。不能据此推断交换区使用时可以拔盘。

两版在独立暂存目录并行打包，各约 78 秒。分别解包后对照 3,160 条路径，内容、链接、类型、权限、属主、秒级修改时间均一致。紧凑版减少 160,128 字节。两版均通过上述虚拟机测试，各自读入和写出 1,024 页，虚拟盘各读写 8,192 个扇区，回读数据一致。六轮停止后立即清除全部成功。[中心检查](https://github.com/ZhiIsland/gs7-center/actions/runs/50577393196)和[市场部署](https://github.com/ZhiIsland/gs7-center/actions/runs/50577392472)通过。

| 布局 | 字节 | 离线样本 SHA-256 |
|---|---:|---|
| standard | 67,873,344 | `30e6e8e4fe7744e3890ee0f99674bec87691b174cc2a4b655aa470c9ddda6754` |
| compact | 67,713,216 | `239614a06888eed6f0878a2eeb574a78b3255571f9ff550d6f7dea8e5c386537` |

## P6-07 通过存储弹窗手动管理外置目录和交换文件

[固件 37209bc](https://github.com/ZhiIsland/gs7-firmware/commit/37209bc) 固定[中心 31dc7d7](https://github.com/ZhiIsland/gs7-center/commit/31dc7d7)。沿用上节的 58624 本地基线。原厂 HTTPS 管理端口下的「存储空间 → USB 与交换空间」提供七项独立操作。仅手动提交，需预先登记专用盘，详见[存储指南](https://github.com/ZhiIsland/gs7-center/blob/31dc7d7/handbook/reference/usb.md)。登录、打开弹窗和全系统内存统计均不扫描外置盘。活动交换区不能拔盘。

- [中心 CI](https://github.com/ZhiIsland/gs7-center/actions/runs/50577947358)与[市场部署](https://github.com/ZhiIsland/gs7-center/actions/runs/50577945849)通过。模拟页面在 320、390、1280 像素视口及 340 像素容器检查七种操作、确认、关窗、超时及 HTTP 隐藏。断网 ARM64 接口测试以替身程序核对参数、退出码、任务互斥和开关。
- 复测时在上节虚拟机命令额外设置 `GS7_VOLUME` 为构建时的只读基线卷名。脚本用本地 58624 SDK 编译独立的测试入口，调用子模块的请求解析与输出处理函数，使用镜像中的原厂运行库和存储工具。省略变量时仍走命令行测试。该入口仅存在于临时测试环境，未集成进固件。
- 虚拟机中用测试标志代替 HTTPS，未运行原厂 httpd 登录认证、真实路由器内核和物理 U 盘。实机 M03、M07、M08 仍待验证。

两份样本并行构建约 102 秒。逐一解包比对 3,160 条路径，九处修改时间不同，内容、链接、类型、权限和属主一致。检查 httpd 和管理页都包含对应入口。紧凑版减少 163,204 字节，实机性能未测。

| 布局 | 字节 | 离线样本 SHA-256 |
|---|---:|---|
| standard | 67,877,732 | `6576187d5bca4641ec945ab98dbd284f2c31d0f6c775fca82e71941a3c9cee5d` |
| compact | 67,714,528 | `d1f99d4d1471f8f588116a0d0242562a7e3e70826bfa487ad63adc3b9e1b9835` |

两版在来宾系统中均通过七项异步任务、活动交换文件拒删、停用后模拟掉盘及 DDNS-Go 三轮立即清除。每次各写出、读入 1,024 页，虚拟盘读写各 8,192 个扇区，4 MiB 回读一致。

## P9-02 子进程启动与多轮性能对照

[固件 d80b2f1](https://github.com/ZhiIsland/gs7-firmware/commit/d80b2f1) 固定[中心 4da7181](https://github.com/ZhiIsland/gs7-center/commit/4da7181)，沿用 58624 基线。内存诊断、存储任务及 DDNS-Go 的子进程在不支持 close_range 的内核上按实际打开项清理文件描述符。保留标准流和任务句柄。[中心仓记录](https://github.com/ZhiIsland/gs7-center/blob/4da7181/handbook/architecture/overview.md#p9-02-子进程文件描述符)包含 ARM64 容器的 CPU 时间对照，仅代表关闭步骤。[中心 CI](https://github.com/ZhiIsland/gs7-center/actions/runs/50578511682)和[市场部署](https://github.com/ZhiIsland/gs7-center/actions/runs/50578511055)通过。

按 P6-07 方式设置 GS7_VOLUME 启用 SDK 测试入口时，另编译并执行仅供来宾系统使用的文件描述符测试。检查降低软上限前打开的高位描述符和保留项。测试程序不写入路由器镜像。实机性能对照使用[多轮采样工具](benchmark.md)，切勿将虚拟机 CPU 时间当作设备收益。

[中心 e065984](https://github.com/ZhiIsland/gs7-center/commit/e065984) 仅增加测试和文档，不改变镜像程序。上一个中心版本 31dc7d7 的断网 DNSPod 测试观察到约 300 秒后自动重试、地址不变时不重复写入、地址变化后更新。详情见[默认轮询记录](https://github.com/ZhiIsland/gs7-center/blob/e065984/handbook/reference/build.md#p7-10-默认轮询间隔)。未验证真实域名。

两种布局并行打包约 300 秒，含容器创建及启动等待。解包后各 3,160 条路径，四处修改时间不同，内容、类型、链接、权限及属主一致。紧凑布局节省 163,148 字节。

| 布局 | 字节 | 离线样本 SHA-256 |
|---|---:|---|
| standard | 67,878,312 | `a242ea24ec52a302bc07baee032ca4f60f7033dfd2cd75e2caac956a44704f07` |
| compact | 67,715,164 | `6bc23b4cf2e957f18afc1504a226419eff116b478e06792681f742e05ed816ae` |

两版均通过目标 SDK 文件描述符清理和保留项测试、UBIFS 上 DDNS-Go 三轮启停与立即清除、七项存储操作、实际换页与停用后掉盘模拟。各自换入和换出 1,024 页并核对了 4 MiB 数据。来宾为 Linux 6.12，未测试设备 5.4 内核、原厂启动登录链和实机恢复。

## P7-11 网页安装、P9-03 可选关闭 UU 与采样工具

[固件 4d54809](https://github.com/ZhiIsland/gs7-firmware/commit/4d54809) 固定[中心 0b5856c](https://github.com/ZhiIsland/gs7-center/commit/0b5856c)，复用 P1-01 基线。下表为本地离线样本，未对外发布，不能作为原厂恢复文件。

| 样本 | TRX 字节 | SHA-256 |
|---|---:|---|
| 标准 | 67,884,836 | `aaec138d6d363d850864c40a15f12d5a1a51bfd94afe8fe8dff506a239673c70` |
| 紧凑 | 67,720,100 | `5ce454f5f952def8dee84baecff6440208624bdab924dd06c062bdfec5fd0a39` |
| 标准布局关闭 UU | 67,881,016 | `beaa0d7ee4aa4611ae5750b56a6dc3566b2b4dacf0e5eef1dce51e65d22edc20` |

三份样本均通过头部与 FIT 校验，内核和设备树与基线一致，根文件系统回读差异符合各自清单。标准与紧凑回读的 3,160 条路径一致。紧凑布局节省 164,736 字节。标准布局关闭 UU 节省 3,820 字节，涉及 rc、ntp 和网页，详见[精简范围及撤销方式](optimization.md)。镜像缩小不会扩大 JFFS。

对三份样本分别运行 `tests/usb_vm.sh`，指定只读基线卷与已核对的上游包。使用 Alpine ARM64 虚拟机、模拟闪存上的 UBIFS、虚拟 USB 和 ext4。以同一中心提交交叉编译的请求测试程序调用处理函数。每份都完成 84 块安装、摘要检查、卸载重挂分区、三轮服务启停与清除，运行期间拒绝移除，停止后经管理接口卸载。虚拟机未联网。三次均通过交换文件检查，分别换入和换出 1,024 页，读写各 8,192 个扇区，回读核对 4,194,304 字节。停用交换并安全卸载后验证断盘状态。

浏览器模拟、本地 ARM64 断网下载替身与虚拟机分别验证不同环节。没有启动整台 GS7 的原厂系统。未覆盖真实 httpd 会话与 TLS 上传、设备访问 GitHub、实际 DNS 更新、时间同步、冷启动、升级接受性或故障恢复。网络与内存采样工具仅通过合成数据测试，未获得实机优化对照。

## P6-08 外置程序池与四版离线镜像

[固件 f8234e5](https://github.com/ZhiIsland/gs7-firmware/commit/f8234e5) 与[中心 d5f1e0e](https://github.com/ZhiIsland/gs7-center/commit/d5f1e0e) 复用 P1-01 只读基线。下表记录单独运行构建脚本得到的本地文件，未发布。后续批量构建输出会因时间戳变化而不同。

| 布局 | UU | TRX 字节 | 相对标准版减少的字节 | SHA-256 |
|---|---|---:|---:|---|
| 标准 | 保留 | 67,886,836 | 0 | `fc57acf8209add24591122a849d198418695301087bbca28e034d59569b7dc29` |
| 紧凑 | 保留 | 67,722,104 | 164,732 | `afebcd6cc722ab72f0e90bc9556df5b6c99b88b3b9f49aede2353b2584de5115` |
| 标准 | 关闭 | 67,883,020 | 3,816 | `5157451b71b44b3c991fbaff2663ced6eb301ded8202de0842edc4db5ad320ee` |
| 紧凑 | 关闭 | 67,718,296 | 168,540 | `88f360421436d407ac598452a1c19fb5233c6f83ba091006f828236af118bc42` |

所有镜像均通过校验和、FIT、内核与设备树比对以及根文件系统回读。保留 UU 的两版共 3,160 条路径，关闭 UU 的两版各 3,157 条。相同 UU 设置下两种布局的内容、权限、属主与链接一致，关闭组有 18 项时间戳不同。标准布局切换 UU 只影响[核对过的十条路径](optimization.md)。

四次断网 ARM64 虚拟机复测使用镜像内的工具与运行库，并用同一中心提交构建临时请求入口。网页操作通过函数级调用测试，未运行原厂 httpd。共用的检查包括内置分块安装、启停与卸载，ext4 目录操作，16 MiB 交换空间和 4 MiB 数据换出、换入及逐字节复核。额外检查包括以下各项。

- 导出后内置副本仍在。外置卷仅有客户端，配置摘要和权限不变。错盘、同大小损坏和重复启动均被拒绝。
- 移除内置程序前后同步并重新挂载模拟闪存上的 UBIFS，四次可用空间均从 21,968 增至 26,932 KiB，增加 4,964 KiB。压缩、回收和文件系统元数据都会影响实机数值，不能用 10,879,138 字节程序长度预测收益。
- 仅剩外置客户端时启动，在无活动交换区的条件下正常卸载虚拟盘，服务仍能查询和停止。缺盘时外置启动及回迁被拒绝，未向空挂载点写入。重新挂载后回迁、校验、移除外置程序并复测内置启动。
- 上述检查不模拟活动交换盘突然掉电。不得拔出活动交换区所在的盘。尚未验证原厂 5.4 内核、GS7 冷启动、联网校时、后台真实认证、真实 DNS 更新、刷写或恢复。

### 批量构建复核

复用同一基线，本机执行一次 `GS7_BATCH=all`，从开始到四份镜像全部通过回读用时 1 分 41 秒。该次运行使用 f8234e5 工作树中开发版 build.sh，脚本 SHA-256 为 `4ceeb12c5698631ccc2321d409c9ff4c839168240cc9e97f5d345ead2644260a`。这项计时不含基线编译或虚拟机测试。与上表单独构建的同版解包树比较，保留组各有 9 条路径、关闭组各有 18 条路径的时间戳不同，其余文件内容、类型、权限、属主和链接一致。上表摘要和虚拟机结论仅对应独立构建的样本。

本地 GPL 5.4 配置启用了 SWAP、SHMEM、UNIX、TMPFS、MEMFD_CREATE、UBIFS_FS，EXT4_FS 和 USB_STORAGE 为模块。ext4 源码提供 tmpfile 和 link 操作，memfd 支持写封印。仍需在设备确认模块加载、挂载选项和运行时行为。

## P6-08 从官方包直接安装到外置盘

[固件 e066200](https://github.com/ZhiIsland/gs7-firmware/commit/e066200) 集成[中心 529c2ac](https://github.com/ZhiIsland/gs7-center/commit/529c2ac)。复用 P1-01 基线（SHA-256 为 `4ba9a9ad5bd6f2a550e5b0d47ed104ac83590dc54814f2b5cc82de7ebb616293`）批量生成以下四版，均通过镜像回读、内核和设备树核对。差值以标准保留 UU 版为基准。

| 选择 | 字节 | 减少字节 | SHA-256 |
|---|---:|---:|---|
| 标准保留 UU | 67,888,040 | 0 | `b45aa9be6e6b4403dffae247a9a4db29098f2c0b3b9365baa9c5b1ca9a295752` |
| 紧凑保留 UU | 67,723,300 | 164,740 | `f208a69686de76fa3007fd6ec72656c825b4db64ed477fe5a1ec90c94316fe74` |
| 标准关闭 UU | 67,884,232 | 3,808 | `843149e7dc7ca53e9f8eb44c5d52595d08994348d387eab475ac09206cdcb940` |
| 紧凑关闭 UU | 67,719,460 | 168,580 | `b12128eda57abcd2c49af465fd48a8a0bed7a506924bba5b85842247e31d383e` |

四次断网 ARM64 虚拟机均使用同一提交的请求测试入口和各自镜像内的工具。模拟下载返回固定官方包，实际 ext4 上完成直装、校验、拒绝覆盖、启动、停止和移除。安装后服务停止，内置目录没有客户端。另在卸载虚拟盘且已删除内置程序后更新配置，重挂后核对新内容。导出再卸载内置程序的对照仍为 21,968 → 26,932 KiB。各次换入换出 1,024 页并验证 4,194,304 字节数据。使用紧凑关闭版的页面、菜单和样式配合基线菜单渲染函数，通过浏览器模拟回归。

**下载验证限制**　原厂 curl 8.17.0 在独立断网容器以服务身份请求未监听的回环地址时返回 0 且没有内容。厂商实现包含额外的调用来源和路径检查。该现象不能证明设备能够下载。安装器还要求固定长度及两层摘要，空响应会失败。实机仍须验证原管理会话、联网下载、域名解析、无盘启动、校时、性能及原厂恢复。测试没有更改厂商的调用限制。

## P2/P6 先选择 U 盘，再确认操作

[固件 0bf29fe](https://github.com/ZhiIsland/gs7-firmware/commit/0bf29fe) 集成[中心 ec62da9](https://github.com/ZhiIsland/gs7-center/commit/ec62da9)，基线与上一批相同。四版均通过批量构建、镜像回读、内核及设备树比对。相对标准保留 UU 版计算减少的字节数。

| 选择 | 字节 | 减少字节 | SHA-256 |
|---|---:|---:|---|
| 标准保留 UU | 67,891,868 | 0 | `74123ba008e4e4a08b5f906a0a2e3132c9e76b7546548c309ec6de388f938b06` |
| 紧凑保留 UU | 67,731,316 | 160,552 | `5885ac56baa10b3903470f6b1453d5577379b4f4e27a5e2f658d5404866577f3` |
| 标准关闭 UU | 67,888,040 | 3,828 | `d501b93e74bfb81a4256553938008ab8d5d63a075d7662e64a2dfeb1835bcc36` |
| 紧凑关闭 UU | 67,727,656 | 164,212 | `3e713144f581655ec0efaaacb3d34a9c44a1c37f4accaecc7176797d4616a0ad` |

在四个断网来宾中，尚未登记的盘和只读盘都没有出现在可选列表中。挂载为可写后，命令行和 SDK 请求入口返回预期的盘名、设备号和登记标识。同一结果仅能领取一次。各版均通过 USB 直装、拒绝覆盖、无盘改配置、回迁、84 块上传和实际内核换页测试。安装包由下载替身提供，上一节列出的联网和设备限制仍然适用。

原厂菜单模板与浏览器模拟另行验证。覆盖手动查找、候选盘选择、取消确认、操作超时、关闭弹窗、内置和外置安装入口、查看技术详情和小屏适配。尚未在真实管理登录会话中验证。镜像仅供离线审查，不代表设备接受该版本。
