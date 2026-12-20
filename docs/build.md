# 从源码构建 GS7 改版固件

## 源码如何组成

| 入口 | 作用 |
|---|---|
| [baseline](../baseline/README.md) | 下载并核对华硕 GPL 和工具链，建立独立编译卷，编译原厂基线 |
| [build.sh](../build.sh) | 只读挂载已编译基线，重编 httpd、gs7-ddns-install 和 gs7-volume，加入中心，重打包并检查差异 |
| [center](../center) | Git 子模块固定中心版本。src/httpd.py、src/native.sh 和 src/integrate.py 实现接口注册、交叉编译和菜单集成 |
| [验证记录](validation.md) | 离线结果、缺口、验收与恢复前提 |

本仓维护改版构建源码。上游 GPL 源码由脚本从华硕下载，部分驱动为厂商预编译文件。仓库不上传厂商原包、工具链、固件和用户配置。使用和再分发各组件前应核对相应许可。

## 本地构建

```sh
git clone --recurse-submodules https://github.com/ZhiIsland/gs7-firmware.git
cd gs7-firmware
python3 tests/integration.py
```

集成测试需要 Python 3 和 Node.js。新环境按 [基线说明](../baseline/README.md) 执行 `bash baseline/prepare.sh`，需要独立 Docker 环境。已有同名卷会停止准备过程。核对输出的原厂镜像摘要后，将其设为环境变量 `GS7_BASE_SHA256`，再运行 `bash build.sh`。默认摘要只对应已经验证的那次本地基线。时间戳、工具链及软件源变化可能导致不同输出。

成功后 `out/<卷名>/` 中有仅供分析的镜像、SHA256SUMS 和 build-record.txt。保留记录时一并保存 `git rev-parse HEAD` 与 `git submodule status`。子模块升级通过审核后更新 Git 指针，构建时不追随远端最新分支。

## 持续集成

GitHub Actions 在推送、拉取请求和手动触发时检查脚本、中心版本、合成菜单页面和管理接口。常规检查不下载厂商固件。单独更新中心指针或集成脚本只执行常规检查。集成脚本变更后应复用已有基线在本地执行 `bash build.sh` 检查镜像。main 更新基线构建脚本或 Dockerfile 时，会自动启动[整机验证](https://github.com/ZhiIsland/gs7-firmware/actions/workflows/baseline.yml)，也可手动触发。临时运行器从公开源重新下载并校验输入，记录两仓提交和镜像摘要。整机验证的基线步骤每分钟报告耗时、日志字节数及增量和可用磁盘空间。增量为零只表示暂时没有新的日志输出。编译日志正文仅留在临时运行器。任务不访问设备，不缓存厂商源码，不发布固件。

## 隔离复现

默认卷名为 `gs7-58624-validation`。复现时使用新的卷名，两个脚本共用同一个 GS7_VOLUME。已有卷会在准备阶段被拒绝。若已有通过审核的本地依赖和校验镜像，可显式设置 GS7_REUSE_IMAGES=1 跳过工具镜像重建。此方式从空源码卷编译，不能证明全新工具环境也能复现。

```sh
export GS7_VOLUME=gs7-58624-repro01
bash baseline/prepare.sh
```

从成功校验的最后一行取得 GS7_BASE_SHA256。核对后导出该变量，执行 `bash build.sh`。各卷的输出相互独立。重复构建同一卷前请归档原有输出。

## 紧凑布局与验收

默认使用 standard。设置 `GS7_PROFILE=compact` 时按[紧凑布局](optimization.md)重排只读文件系统，并额外回读校验。两种结果分目录保存，均须保留 SHA256SUMS 和 build-record.txt。使用[性能对照](benchmark.md)记录前后数据，另见[实机验收表](acceptance.md)。

## 批量构建

已有经过验证的基线时，可在一次调用里复用同一套原生程序，避免为每个布局重新编译后台、安装器与存储工具。原生程序只在本次构建使用，不读取其他批次缓存。默认单版构建仍使用原输出目录。

| 方式 | 选择的样本 |
|---|---|
| `GS7_BATCH=layouts bash build.sh` | 标准和紧凑布局，默认保留 UU |
| `GS7_BATCH=layouts GS7_UU=off bash build.sh` | 两种布局都关闭 UU |
| `GS7_BATCH=all bash build.sh` | 两种布局和两种 UU 选择的四个组合 |

批量模式不能设置 `GS7_PROFILE`。四版模式也不能另设 `GS7_UU`。关闭 UU 仅支持已核对的 P1-01 输入。批量模式并发解包、压缩和回读，各有独立暂存目录，需要比单版更多的内存和磁盘空间。输出保存在打印的 `out/<卷名>/batch-<中心提交>.<随机后缀>/`，逐版保留日志、镜像、构建记录和摘要。任何版本失败都不能将整批视为通过。可用 `python3 -B tests/test_variant_build.py` 在临时目录验证分派、次数和失败路径，合成测试不会调用真实 Docker。

## 比较两个本地构建

使用 `python3 tests/compare_builds.py LEFT.trx RIGHT.trx` 比较两个可信的本地镜像。该命令在本机离线 Docker 容器内核对 CRC 和 FIT 散列，并输出 JSON。分别检查内核、设备树、根文件系统和时间戳。退出成功只表示完成分析，差异需查看 changed_components 和 rootfs。工具不会验证厂商签名。

### 使用本地原厂 BusyBox 测试诊断

先按中心仓的[构建指南](https://github.com/ZhiIsland/gs7-center/blob/main/handbook/reference/build.md)准备默认 SDK 卷与 ARM64 Alpine 3.22 镜像。在支持 ARM64 执行及 volume-subpath 的 Docker 环境，在固件仓运行 `bash tests/stock_memory.sh`。可通过 `GS7_VOLUME` 指定已编译的原厂运行库卷，交叉编译仍使用默认工具链卷。仅使用可信的本地构建。

脚本先运行中心 ARM64 接口回归。再只读挂载原厂目标目录的程序和库，使用断网、临时目录和仅用于切换用户与组的两项能力，检查同步及异步诊断。不接入路由器，不写编译卷。

## USB 直装和配置分离回归

本地已有可信的 `gs7-58624:audit`、`gs7-58624:deps`、`gs7-usb-check:arm64` 和构建时的基线卷时，在本仓使用以下命令。选择已独立核对过的镜像和官方 DDNS-Go v6.18.2 Linux ARM64 包。不要使用来源不明的文件。

```sh
GS7_VOLUME=gs7-58624-p1-01 GS7_DDNS_ARCHIVE=/absolute/path/ddns-go_6.18.2_linux_arm64.tar.gz \
  bash tests/usb_vm.sh /absolute/path/sample.trx "$EXPECTED_SHA256"
```

核对当前提交锁定的中心与镜像记录相同。来宾机没有网卡，临时 curl 替身只接受固定地址、参数和降权身份，输出已核验的发布包。此替身只存在于虚拟机。确认日志分别包含 `PASS P6-08 direct install`、`PASS P6-08 updated configuration` 和 `GS7_VM_PASS`。若看到旧样本跳过直装，不能用来证明新版通过。该检查不覆盖设备联网、原厂 HTTPS 认证或真实 DNS。

测试带有选盘功能的样本时，还需确认出现 `PASS manual USB picker`。未标记和只读的虚拟盘均应得到空列表。可写且具备登记标识时，测试检查身份字段和已领取的结果不能再次读取。未设置基线卷时只测命令行，不覆盖网页任务。

首次登记测试需检查 `PASS manual USB registration`。来宾先验证已有文件、非空恢复目录、只读和挂载身份变化均不能登记。随后用已确认的候选项创建唯一标识，复查权限、内容和重复提交，并将新标识用于后续直装、启停、迁移与换页测试。来宾显式将虚拟盘设为专用权限，不能据此推断原厂默认挂载权限满足要求。

本地包直装还须检查 `PASS P6-08 offline 84-chunk USB upload`。使用同一 SDK 接口入口，把提取的程序分块上传三次，依次验证拒绝损坏程序、安装成功和拒绝覆盖。此检查不使用下载替身。

检查新版服务状态时，日志须包含 `PASS DDNS settings`，旧版的跳过提示不能作为证据。还需核对三行 `DDNS memory internal`、一行 `DDNS memory usb` 及 `GS7_VM_PASS`。测试只在断网来宾内读取专用身份进程的常驻内存与峰值。进程退出后对应文件可能消失，逐项读取并要求系统初始进程可见、运行时只有一个客户端、停止后不再观察到客户端。不能凭启动时读数推算联网长期占用。

单盘虚拟内存检查使用 256 MiB 虚拟盘，在来宾里顺序创建和删除各档交换文件。每版日志均须包含 16、32、64、128 MiB 四条 `PASS swap-info`、四条 `verified 4194304 bytes` 和最终的 `GS7_VM_PASS`。每档检查启停前后与换页后的状态。旧镜像跳过单盘信息检查时，仅执行原有 16 MiB 换页流程。来宾使用虚拟设备，宿主不启用交换区。

P9-06 每版还要检查 `PASS direct DDNS status internal` 和 `PASS direct DDNS status usb-unmounted` 各一次。仅在临时虚拟机内移走辅助程序，内置启动和外置启动后正常卸载虚拟盘各查询 64 次。检查同一客户端及监管进程、前后文件描述符数量、响应格式和恢复后的停止操作。旧版的 SKIP 不计入结果。不要在真实路由器上移动系统文件。

## 无 U 盘启动软件中心测试环境

准备条件和上节相同。指定下列模式后，虚拟机不连接 USB 控制器、存储盘和网卡。缺少 SDK 或官方客户端时直接退出，避免退回到仅测试命令行。

```sh
GS7_VM_MODE=diskless GS7_VOLUME=gs7-58624-p1-01 \
  GS7_DDNS_ARCHIVE=/absolute/path/ddns-go_6.18.2_linux_arm64.tar.gz \
  bash tests/usb_vm.sh /absolute/path/sample.trx "$EXPECTED_SHA256"
```

检查六行 `PASS diskless`、`PASS direct DDNS status internal`、`PASS UBIFS offline DDNS lifecycle` 和最后的 `GS7_VM_PASS`。没有盘时不能创建挂载目录，申请从缺失的外置盘启动或开启虚拟内存都应被拒绝。内置分区暂时只读时，原有设置仍能查询，写入应报错。测试临时改变的挂载状态只在来宾内有效，请勿在路由器上修改挂载状态来复现。

该模式使用 Alpine 内核和测试启动脚本，调用镜像提取的工具与对应中心源码编译的测试入口。没有启动华硕的内核、初始化程序或实际管理服务器，不能作为 M02 或 M03 的实机验收结果。

## P9-07 空闲时的监管进程

沿用上述有盘和无盘命令。旧版与新版都用本次测试脚本。确认每个 `PASS direct DDNS status` 前有一条相应的 `P9-07 DDNS idle`。从来宾的启动时间核对采样窗口约为 3 秒。核对两端的客户端和监管进程身份、进程存活状态以及监管进程的主动上下文切换差值。读不到计数时记录为 `unavailable`，不能当作零。不要将不同内核的计数直接比较，或由计数估算节电量。

## P6-09 无盘恢复开关

使用上面的无盘模式。新测试入口只增加三条固定开关组合，要求出现 `PASS settings restore` 和最终的 `GS7_VM_PASS`。在未挂载、正常、重新挂载及只读的内置文件系统上核对写入边界。旧版不支持时本项失败。此检查只走隔离的测试入口，网页认证与恢复预览另测。

## P7-15 异常退出与手动恢复

用 P6-09 的同一批镜像和固定客户端，在无盘和有盘模式执行上述虚拟机测试。故障注入只在没有网卡、没有宿主设备直通的 QEMU 来宾内运行，由 PID 1 入口和专用内核参数约束。不要在路由器或宿主机执行来宾脚本。

- 两种模式都要出现 `PASS bounded restart internal`。每次只允许一个低权限客户端，核对父进程、监管进程打开的文件数和配置摘要。两次自动重启后再次退出，检查停止状态与配置读取，再手动启动、停止。
- 有盘模式还要有 `PASS bounded restart usb-unmounted` 与 `PASS manual restart and stop`。先确认全机没有活动交换区，正常卸载虚拟磁盘。自动重启复用内存副本，重试耗尽后缺盘拒绝新启动。重新挂载并手动启动，再次正常卸载后须能主动停止。
- 最后核对 `GS7_VM_PASS`。虚拟机没有外部网络，不能证明解析结果。新地址提交由[中心仓的回环测试](https://github.com/ZhiIsland/gs7-center/blob/51a7a45/handbook/reference/build.md#p7-15-异常退出后继续更新)独立验证。

## P9-08 内置容量读数

在上述虚拟机命令中提供 SDK 卷和固定客户端。有盘和无盘都要出现 `PASS capacity snapshot initial`，同一条状态响应里内置存储、开关恢复和 DDNS-Go 的可用容量必须一致。无盘模式还要求只读挂载时不显示可写空间，重新挂载后出现 `PASS capacity snapshot remounted`。最后核对 `GS7_VM_PASS`。调用次数由中心仓的 `tests/storage_snapshot.py` 在隔离环境单独统计。

## 批量核对四版构建记录

在仓库根目录执行 `python3 -B tools/batch_report.py 本批目录 --previous 上批目录`。目录取构建输出中的 `Batch verified` 路径。省略上批目录时以本批标准保留 UU 版为参照。

工具只读检查每个版本的机型、布局、UU 开关、两仓提交、基线和构建脚本摘要，重算四份 TRX 的 SHA-256 并核对各自两份记录。输出 Markdown 表格，不写入发布文件。缺项、混批、重复或多余的镜像都将停止检查。它只能确认本地记录与文件一致，不能验证签名、来源、可刷写性或实机运行。
