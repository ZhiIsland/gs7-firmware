# P9 · 可选的 SquashFS 紧凑布局和 UU 精简

在 GS7 标准版 58624 的本地 GPL 基线上，紧凑布局比同参数重新打包少 **164,048 字节（约 160 KiB，0.26%）**。两组解包后核对 3,150 条路径，文件内容和检查的元数据一致。节省发生在只读根文件系统，不会增加独立 JFFS 卷的可用空间。现有数据不足以说明设备启动、后台访问或转发速度有改善。

## 方案和撤销

[打包工具](../tools/compact_rootfs.py) 默认使用 `standard`。显式传入 `--profile compact` 时，按文件后缀及相对路径生成排序表，让同类文件靠近，并用 `-tailends` 把大文件尾部不足一块的数据也放入共享碎片块。两组都使用 XZ、128 KiB、无填充、全 root 属主、不附带扩展属性，与当前打包设置一致。工具不增删源目录文件，不改服务、驱动、菜单、区域设置或启动顺序，不引入外部存储。

在已准备本地只读基线卷和 `gs7-58624:audit` 镜像的固件仓根目录运行以下回归。脚本不拉取镜像，断网、只读挂载基线，输出只在容器的临时内存文件系统中存在，容器退出即清理。

```sh
bash tests/compact_rootfs.sh
```

使用相同的 `GS7_VOLUME` 和 `GS7_BASE_SHA256`，先运行 `bash build.sh`，再运行 `GS7_PROFILE=compact bash build.sh`。紧凑版输出在对应卷目录下的 `compact/` 子目录，构建记录含 profile。默认布局保留，取消变量即可恢复原打包方式。脚本对紧凑布局单独执行以下命令。

```sh
python3 -B /compact_rootfs.py /tmp/root /build/root.sqfs --profile compact
```

仅接受可信的全 root 临时树。输出必须在树外且尚不存在，输出目录需支持硬链接。工具把候选镜像重新解包，比对文件类型、权限、属主、组、秒级修改时间、文件长度、SHA-256、硬链接关系和符号链接目标，再复查源树。出现差异、歧义排序路径或输出冲突时停止。撤销时使用新构建目录，恢复原有打包命令或指定 `--profile standard`。这能恢复布局策略，不保证恢复构建时间戳或逐字节相同的镜像。FIT、镜像头、体积上限及组件差异仍须按[原有流程](build.md)复核。

## 只读基线测量

本次使用本地原厂源码编译结果，未使用官方升级 ZIP。基线 `image/GS7.trx` 的 SHA-256 与[既有记录](validation.md)一致，为 `f76dcde5210adc68449bb9b0cd7df52acad310a3806524c291787c52fed7b8dc`。脚本固定检查 `target.image` 的 SHA-256 为 `57e732cf29f6feac416d8d2a873aab226e23fd609d1a7bf04d30fcc9e83068d8`。原始 SquashFS 超级块记录 64,093,520 字节。比较收益以同一目录重新压缩的对照组为准。

| 方案 | SquashFS 字节 | 比对照组减少 |
|---|---:|---:|
| standard，沿用原参数 | 64,090,400 | 0 |
| 仅合并文件尾部，单独筛选试验 | 63,989,475 | 100,925 |
| compact，合并文件尾部并按后缀及路径排序 | 63,926,352 | 164,048 |

镜像由 mksquashfs 4.6.1、6 个工作线程生成。每种布局先解包核验一次，再用 4 个线程交替解包到临时内存盘，各测四次，只计 unsquashfs 墙钟时间。两轮独立运行的中位数如下。

| 轮次 | standard | compact |
|---|---:|---:|
| 首轮 | 482.6 ms | 487.9 ms |
| 增加异常路径回归后 | 460.0 ms | 458.3 ms |

两轮快慢顺序相反。容器内存盘整树解包无法模拟真实闪存的随机读取。基线 Linux 5.4 配置启用了 SquashFS XZ，碎片缓存为 3，内核 `fs/squashfs/file.c` 提供碎片读取路径。重新排序和共享尾块仍可能改变缓存命中与冷启动延迟。需在可恢复的测试机上按 M11 比较启动、后台首次加载、无线、有线、温度和恢复原布局后的表现。此处记录的是原厂基线。集成中心后的两份整机镜像对比见[验证记录](validation.md)，均未刷写。

## 默认保留现有功能

早期逐步删除试验在同参数对照组下，保留 EN、CN、TW 三种语言得到 61,796,680 字节，再删测速和部分文件服务得到 59,987,090 字节。这些方案会影响语言回退、测速或文件访问，本次没有采用。保留所有语言、Ookla 和 lighttpd。

默认 `GS7_UU=stock`，保留 UU 游戏加速。紧凑布局和 UU 精简是相互独立的选择。仅修改压缩布局时不会改变 UU 功能。

## P9-03 · 单独关闭 UU 游戏加速

仅用于 GS7 标准版 58624 已核对的离线开发构建。构建时显式指定 `GS7_UU=off`。不会更改现有路由器、清理设备上的旧配置或处理已下载的第三方文件。

### 构建与撤销

在固件仓根目录准备已固定的中心子模块、P1-01 只读基线和本地工具镜像。先用[隔离测试](../tests/uu_off.sh)核对适配，再通过固件构建脚本生成独立样本。

```sh
export GS7_VOLUME=gs7-58624-p1-01
export GS7_BASE_SHA256=4ba9a9ad5bd6f2a550e5b0d47ed104ac83590dc54814f2b5cc82de7ebb616293
bash tests/uu_off.sh
GS7_UU=off bash build.sh
```

输出位于 `out/gs7-58624-p1-01/uu-off/`，文件名后缀为 `-uu-off.trx`。如同时设置 `GS7_PROFILE=compact`，输出位于 `compact/uu-off/`。构建记录包含 `uu` 选项，关闭时另记工具摘要。撤销时在相同基线和压缩布局上重新运行 `GS7_UU=stock bash build.sh`。每次从只读基线重新解包，原版目录与关闭版分开。此处的撤销仅恢复构建选项，整机恢复另见[恢复要求](recovery.md)。

### 实际调用与保留项

- 该基线的 `router/.config` 启用了 `RTCONFIG_UUPLUGIN`。实际使用的 `router/ntp/ntp.c` 在时间同步路径调用 `rc exec_uu`，`router/rc/rc.c` 负责命令分派。`router/rc/ntp.c` 也含相关源码，不能单凭该文件判断此型号的实际入口。
- [精简工具](../tools/uu_off.py)只在临时目录关闭上述两个源文件中的 UU 条件分支，编译 `ntp.o` 和 `rc.o` 并重新链接。预编译 `rc/private.o` 的 UU 实现位于独立函数节。移除引用后原链接器会回收该节。工具不修改预编译输入，不删除 NTP、系统初始化或共享库。
- 删除三个专用资源 `UUAccelerator.asp`、`images/UU_Logo_RGB.svg`、`images/New_ui/icon_UU.png`，同步移除 `menuTree.js`、`GameDashboard.asp`、`state.js` 和两份样式中的 UU 入口、跳转与图标引用。保留其他游戏功能的页面代码。共享 `libwebapi.so` 中仍有 `is_uu_accel` 能力查询，语言字典也保留。第三方管理客户端是否仍报告该能力待测。
- 对照重编先逐字节比对原厂两个目标文件与安装后的可执行文件。关闭版校验源文件、原二进制、候选二进制及界面文件的固定 SHA-256，检查动态依赖列表不变、`exec_uu` 符号与监控脚本下载字符串消失。输入不匹配时停止，不能套用到未知固件。中心镜像检查另核对允许变化的路径、权限和打包后的内容。

### 验证边界

隔离测试以 `target.image` 的 SHA-256 `d7159150d4abac0030f81ef071c8916d5448373ff2a0e22f01f3268d3c2b993a` 为输入。测试不执行原厂目标程序，不访问真实设备。关闭后 `sbin/rc` 从 3,267,360 降至 3,263,256 字节，`usr/sbin/ntp` 仍为 10,208 字节。移除的三个专用资源共 10,925 字节。这些是未压缩文件大小，不能据此推算 TRX 压缩收益、内存占用、启动时间或 JFFS 空间。

实机 M11 仍须对比原版及关闭版的冷启动、联网、首次和后续校时、管理登录、游戏仪表盘和其他加速功能，检查没有 UU 监控进程或下载活动。再恢复原版并重复检查。未完成原厂恢复演练前不在日常使用的路由器上试刷。

## P9-05 长时间内存采样

在相同负载下分别记录原厂、空载中心、运行插件以及启用交换区的时间段。每段注明固件、负载和采样时长。使用已配置的 SSH 主机别名，从电脑执行以下只读采样，结果保存在电脑上。无需在路由器安装 Python。

```sh
ssh -T gs7-test sh -s -- 61 60 <tests/memory_sample.sh >samples.jsonl
python3 -B tests/router_benchmark.py memory --input samples.jsonl
```

默认示例每分钟采样一次，共 61 个点。查看可用内存最低值、首末变化、换入换出页数与 OOM 次数。缺少计数、设备重启或计数回退时，不能将全程变化记作零。短时波动不能单独证明内存泄漏。离线回归使用 `python3 -B tests/router_benchmark.py memory-test`。当前只验证了合成输入，尚无改版设备长期运行数据。

`swap_KiB` 把每次采集的 SwapTotal 与 SwapFree 配对计算。查看启用样本数、最大容量、已用空间峰值和占比峰值。容量可变时两个峰值可能来自不同时间点。交换区未启用时占比为空。可用值大于总量时计入 invalid 并跳过，旧报告缺少这两项时峰值为空。该数据是系统所有交换区的合计，不能单独归因于某块 USB 盘。结合换页计数和响应时间评估是否有必要启用交换区。

### P9-03 无外接存储时的启动文件与网络服务

**软件中心没有新增开机脚本，也没有把下表中的核心服务或动态库放到 U 盘。** 本次在断网容器内逐个解包官网 58624、P1-01 本地 GPL 基线和中心 1aace1b 四版镜像。只读比较文件与启动依赖，不运行路由器程序。六个系统都没有挂载用户存储。

| 对照范围 | 离线结果 |
|---|---|
| 启动脚本与工具脚本 | 45 个 `.sh` 和另外 21 个以 `#!` 开头的普通文件，内容、权限和属主均相同 |
| 默认配置 | `rom/etc/` 和 `etc_ro/` 下 97 个路径，文件内容和链接目标相同。官网的 `rom/etc/afc/location_ref.cfg` 权限为 0644，基线和四版为 0755 |
| 系统初始化、热插拔、看门狗、联网、拨号、DNS、对时、防火墙、无线和管理后台 | [17 个入口](../tests/service_boundary.py)通过内置路径找到 41 个去重后的程序和动态库，依赖名称及解析到的目标一致。另将软件中心两个辅助程序加入检查时为 44 个 |
| 相对 P1-01 的全部网页目录外改动 | 保留 UU 的两版均仅修改 httpd、新增 gs7-ddns-install 和 gs7-volume。关闭 UU 的两版额外修改 rc 和 ntp。四版都保留原有入口权限，两个新程序为 root 所有且权限 0500 |

`/sbin/init`、`/sbin/wanduck`、`/sbin/hotplug` 等共用 rc。关闭 UU 会替换这个启动程序，因此即使启动脚本不变，也必须检查冷启动、首次校时、断网重连、USB 事件和 DHCP。测试同时核对 rc、ntp 的固定摘要和 `exec_uu` 命令标记，避免误用另一种构建。

官网与 GPL 基线的 41 个文件里有 7 个存在差异，涉及 BusyBox、libc、libasc、libcrypto、liblldpctl、libshared 和 networkmap。这些文件在四版中均沿用 GPL 基线。liblldpctl 还保留各自的编译目录搜索路径，两个目录在镜像里均不存在。测试仅允许这两种已知缺失路径，继续从系统内置目录查找依赖。

此处比较 ELF 的解释器和声明的动态依赖，不检查运行时额外加载的库、NVRAM、设备保留的设置、挂载时序或启动过程中实际执行的命令。尚未验证真实无盘冷启动、网络连通性与对时，相关结果保留在 M02、M11。

#### 复核方法

从固件仓根目录运行。第一条使用合成文件模拟动态库缺失、路径指向外接盘、无扩展名脚本识别和误改配置等情况。第二条要求已有 P1-01 基线卷、审计工具镜像及该批五份 TRX 副本，按摘要识别输入，临时目录随容器销毁。

```sh
python3 -B tests/test_service_boundary.py
docker volume inspect gs7-58624-p1-01 >/dev/null &&
docker run --rm --pull=never --network none --read-only --cap-drop=ALL --security-opt=no-new-privileges \
  --tmpfs /tmp:rw,nosuid,nodev,noexec,size=1g --memory=3g --cpus=4 \
  -v gs7-58624-p1-01:/work:ro -v "$PWD/tests:/audit/tests:ro" -v "$PWD/tools:/audit/tools:ro" \
  -v "$PWD/out/GS7-1aace1b:/input:ro" gs7-58624:audit sh -ec '
    python3 -B /audit/tests/check_services.py \
      /work/src/asuswrt/release/src-mtk-7988_7990/router/aarch64-musl/target.image \
      /input/recovery-official/*.trx /input/0*/*.trx
  '
```
