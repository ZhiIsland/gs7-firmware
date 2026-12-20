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

## 比较两个本地构建

使用 `python3 tests/compare_builds.py LEFT.trx RIGHT.trx` 比较两个可信的本地镜像。该命令在本机离线 Docker 容器内核对 CRC 和 FIT 散列，并输出 JSON。分别检查内核、设备树、根文件系统和时间戳。退出成功只表示完成分析，差异需查看 changed_components 和 rootfs。工具不会验证厂商签名。

### 使用本地原厂 BusyBox 测试诊断

先按中心仓的[构建指南](https://github.com/ZhiIsland/gs7-center/blob/main/handbook/reference/build.md)准备默认 SDK 卷与 ARM64 Alpine 3.22 镜像。在支持 ARM64 执行及 volume-subpath 的 Docker 环境，在固件仓运行 `bash tests/stock_memory.sh`。可通过 `GS7_VOLUME` 指定已编译的原厂运行库卷，交叉编译仍使用默认工具链卷。仅使用可信的本地构建。

脚本先运行中心 ARM64 接口回归。再只读挂载原厂目标目录的程序和库，使用断网、临时目录和仅用于切换用户与组的两项能力，检查同步及异步诊断。不接入路由器，不写编译卷。
