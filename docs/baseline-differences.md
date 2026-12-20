# P1-02 · GS7 58624 两次本地基线差异

两份镜像均来自华硕 GPL 构建，未集成软件中心，也不代表官网恢复包。独立构建复用了已有工具镜像。两次输出存在字节差异，现有证据不足以确认运行行为相同。

| 本地样本 | 字节数 | SHA-256 |
|---|---:|---|
| 早期分步编译与续编 | 67,653,416 | `f76dcde5210adc68449bb9b0cd7df52acad310a3806524c291787c52fed7b8dc` |
| 独立源码卷构建 | 67,653,108 | `4ba9a9ad5bd6f2a550e5b0d47ed104ac83590dc54814f2b5cc82de7ebb616293` |

## 镜像与内核

设备树和 FIT 后的尾部数据相同。压缩内核减少 384 字节，SquashFS 增加 76 字节，整包减少 308 字节。外层时间、长度和校验值以及 FIT 时间发生变化。

解压后两个内核均为 10,237,960 字节。对两个文件同一位置、同一长度的字段做内存比较，差异限于两处日期时间、一处 GNU Build ID 和三条内嵌 newc 归档的修改时间。仅在比较时忽略这些字段，其余字节相等。此结果不解释构建标识的生成原因。

## 根文件系统

各有 3,150 条路径，无增删或属主、权限差异。3,112 条路径仅修改时间不同。其余 17 个内容变化的文件分为五组。

| 数量 | 路径 | 观察与限制 |
|---:|---|---|
| 13 | `bin/busybox`，`usr/lib/` 下的 `libcrypto.so.1.1`、`libgcrypt.so.11.8.0`、`libgdbm.so.3.0.0`、`liblldpctl.so.4.8.0`、`libshared.so`，`usr/sbin/` 下的 `lighttpd`、`lldpcli`、`lldpd`、`miniupnpd`、`openvpn`、`socat`、`stubby` | 变化仅落在符合日期或时间格式的字段，忽略后逐字节相同。只检查构建元数据 |
| 1 | `usr/sbin/rdisc6` | 除日期外，相邻的 12 位十六进制标识也不同。忽略两处后字节相同。标识来源尚未确认 |
| 1 | `lib/modules/5.4.281/modules.dep` | 两份各 155 行。模块记录顺序不同，按模块名对应后有 13 行依赖排列不同。对每行依赖排序并保留重复项后相同。实际加载顺序待验证 |
| 1 | `usr/bin/jq` | 内嵌配置参数中 `-DGS7` 出现次数由 2 增至 4，去除此项后参数字符串相同。另有包含 `.text` 在内的 5 个 ELF 节字节不同，尚不能把所有差异归因于参数重复。目标文件和隔离运行结果见下文 |
| 1 | `rom/dh2048.pem` | 仅登记文件内容不同。未解析、导出或判定原因 |

## 复核方法

只使用本地可信构建产物，先准备本仓的 `gs7-58624:audit` 镜像。以下命令从固件仓根目录运行，依次传入早期和独立构建的文件路径。

```sh
python3 -B tests/compare_builds.py /path/to/first.trx /path/to/second.trx
python3 -B tools/classify_baselines.py /path/to/first.trx /path/to/second.trx
```

两条命令均在断网容器内读取只读输入，临时解包至内存文件系统，不执行镜像中的程序。第一条核对组件及路径元数据。第二条复用镜像头与组件校验，按上述样本的路径分类，只输出比较指标。对其他构建应另查未分类路径、增删和无法匹配的字段。校验范围不含扩展属性、硬链接拓扑、厂商签名或实机验收，另见[验证记录](validation.md)。

## 模块加载顺序

两卷均启用 BusyBox 的完整 modprobe。核对 `busybox/modutils/modprobe.c` 与 `modutils.c`，加载时反向遍历该行依赖并跳过已加载模块。按每次请求从空集合开始检查，两份清单均没有缺失记录、重复依赖、遗漏的间接依赖或前置依赖逆序。这个检查不模拟卸载、直接调用 insmod、驱动初始化失败或并发请求。

13 行排列变化中，首次请求 `mt_wifi` 时，早期样本先尝试加载 mtkhnat，独立样本先尝试 compat。单独请求 ext4 时，jbd2 和 mbcache 的相对顺序也发生了变化。原厂 `rc/sysdeps/init-ralink.c` 和 `rc/usb.c` 存在对应的模块请求。实机还需记录预加载状态、启动日志、无线和外置盘实际表现。

## jq 1.7.1 目标文件与运行对照

两个编译目录各 139 个目标文件，仅 `src/main.o` 字节不同。该对象的代码段、两份 main.c、版本头文件和 libjq 共享库分别相同。两次进入 jq 构建的 make 层级为 2 和 4。顶层及 router 的 Makefile 会追加机型宏，config.log 与生成的 config_opts.inc 均记录了两次和四次机型宏，与不同调用层级相符。

配置字符串从 365 增至 377 字节，随后零字节由 3 增至 7。对象的只读数据段其余内容相同。572 条代码重定位记录中有 66 条变化，均为加数增加 16，符合只读数据段长度变化。这里对照的是链接前的对象，未证明最终程序的每个节差异都由此产生。

复查时将下面的卷名替换为已存在的可信本地构建卷。第一步只读比较目标文件。第二步需要本地 ARM64 Alpine 3.22 和支持 volume-subpath 的 Docker，在无网络、无额外权限的容器内使用各卷自己的加载器和 jq。只对可信构建执行。

```sh
base=src/asuswrt/release/src-mtk-7988_7990/router/jq-1.7.1
docker run --rm --pull=never --network none --read-only --cap-drop=ALL --security-opt=no-new-privileges --memory=512m \
  -v "$PWD/tools/compare_jq_objects.py:/compare_jq.py:ro" \
  -v gs7-58624-validation:/first:ro -v gs7-58624-p1-01:/second:ro \
  gs7-58624:audit python3 -B /compare_jq.py "/first/$base" "/second/$base"
python3 -B tools/test_jq_runtime.py gs7-58624-validation gs7-58624-p1-01
```

筛选排序、中文正则匹配、缺省值求和、布尔假值和截断 JSON 共五组样例的标准输出和退出码均与预期一致。未比较错误文本、全部 jq 功能或路由器上的调用环境。
