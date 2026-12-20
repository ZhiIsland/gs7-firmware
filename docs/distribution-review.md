# P1-04 · 软件中心与 httpd 组合分发核对

**尚未确认整机镜像的再分发权限。** 本页按构建批次记录 GS7 58624 的集成关系与分发范围，供核对[本仓许可](../LICENSE)、[第三方声明](../NOTICE.md)和[中心许可](https://github.com/ZhiIsland/gs7-center/blob/70786f5f4c16000b5bf5fb836cf3304894a03610/LICENSE)时使用。

## d0ae168 批次的分发结论

[固件 d0ae168](https://github.com/ZhiIsland/gs7-firmware/tree/d0ae16833fa212ebdd5eba79cb4aefecf56a64a9) 固定[中心 e4ed165](https://github.com/ZhiIsland/gs7-center/tree/e4ed165c431dd317c4a0cdfac8aa8572272e1aa2)。本次只读核对构建脚本、仓内文件和已取得的上游归档。**整机 TRX、改版 httpd、原厂恢复包和预编译组件继续暂缓发布。** 下列记录用于安排授权复核，不构成法律意见。既有离线测试、文件摘要和公开下载地址都不能代替授权。

| 交付方式 | 本批次的处理 |
|---|---|
| 软件中心源码和构建说明 | 独立原创部分沿用[非商业源码共享许可](../LICENSE)。GPL 组件保留其原许可及接收者的权利，包括按 GPL 条件商业分发的权利。组合授权未解决前，保持厂商材料由构建者自行取得。 |
| 诊断插件 | 市场提供内存诊断、系统运行时间各两版。单包转发另附对应许可、声明和源码信息。嵌入管理程序或页面时须按对应组合单独核查。 |
| SmartDNS、DDNS-Go、AdGuard Home | 继续由用户向上游取得原包。固件构建清单包含前两者的自研安装器，未列入这三个上游程序。AdGuard Home 仅用于隔离实验。不要将本地测试包、已装目录或 SDK 重打包结果上传到市场、发布附件或公开构建产物。 |
| Koolshare 插件 | 仅保留兼容性调查。当前两个候选均不收录原包、脚本、页面、图标或二进制。 |

### SmartDNS 与其他上游原包

[构建脚本](../build.sh) 将 `gs7-smart-install` 放入 `/usr/sbin`。[中心页](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/src/smart.js) 提供官方下载和 GPLv3 链接，用户选择原始压缩包后，经管理后台传给[安装器](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/tools/smart_install.c)。本批次只支持安装、检查与卸载。安装器和上游程序分别核对。

| 已取得的归档 | 归档中的许可依据 | 分发前还需取得的材料 |
|---|---|---|
| [SmartDNS Release48.5](https://github.com/pymumu/smartdns/releases/tag/Release48.5)，ARM64 Linux all | `smartdns/ReadMe.md` 明示 GPL v3，`smartdns/LICENSE` 含完整 GPLv3。 | 与该发行二进制匹配的源代码、补丁、构建和安装脚本、第三方依赖清单及各自许可。按实际提供方式落实 [GPLv3 第 4 至 6 节](https://www.gnu.org/licenses/gpl-3.0.html)要求，若适用，补齐用户产品的安装信息。 |
| [AdGuard Home v1.0.2](https://github.com/AdguardTeam/AdGuardHome/releases/tag/v1.0.2)，Linux ARM64 | `AdGuardHome/LICENSE.txt` 含完整 GPLv3。 | 如拟分发，另核对对应源码、构建选项、嵌入资源、依赖许可及源码交付方式。第三方过滤规则或订阅另查授权。 |
| [DDNS-Go v6.18.2](https://github.com/jeessy2/ddns-go/releases/tag/v6.18.2)，Linux ARM64 | `LICENSE` 为 MIT，版权声明为 `Copyright (c) 2020 jeessy`。 | 如提供程序副本，随附完整 MIT 版权、许可及免责声明，核对编入程序的其他依赖和资源。 |

SmartDNS 官方包为 9,216,268 字节，SHA-256 为 `29dcd8154ea8a21d33ae027bdbe4914dfda17114693fb99d7f686761c12e2bee`。逐个核对包内三个目标文件，其长度和 SHA-256 均与[固定清单](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/src/smart_files.h)一致。安装器仅将 `smartdns`、`libc.so`、`libgcc_s.so.1` 写入内置目录，未复制原包许可、安装脚本或管理页面。**直接分享该目录会遗漏许可文件。** 需分别取得包内 musl 和 GCC 运行库的版本来源、版权与许可文本，核实 [GCC 运行库例外](https://www.gnu.org/licenses/gcc-exception-3.1.html)对具体构建是否适用，并查清静态编入的代码。不能凭同名文件沿用路由器系统库的结论。

两份 GPLv3 文本 SHA-256 均为 `3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986`。这只确认许可证正文一致。若日后在项目下载页直接提供 GPLv3 程序，按第 6(d) 节采用网络交付时，应在二进制旁清楚说明如何免费取得该版完整对应源码，验证实际下载和重建，并维护所需的可用性。另需把 SmartDNS 的来源和授权范围补入拟随包交付的第三方声明。

### 诊断脚本与管理程序

- 逐字节对照 `70786f5` 和 `e4ed165` 的 `docs/plugins/*.tar.gz`，四个压缩包均未变动。内存诊断 1.0、1.1 各含 `manifest.json`、`memcheck.sh`，运行时间两版各含 `manifest.json`、`payload`。四包均未内附许可。市场下载页已单列[许可与声明](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/docs/GS7-LICENSE.txt)和对应源码。仍需留存四份脚本及相关界面资源的作者、提交来源和授权记录。
- [页面生成脚本](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/src/integrate.py) 将含诊断内容的 `bundle.js` 嵌入原厂模板。[package.h](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/src/package.h) 中两份 1.0 回退脚本随 httpd 编译。[外置副本工具](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/src/volume_diag.h) 通过 `GS_DIAG_PINS_ONLY` 只引入版本和摘要校验部分，运行时读取通过校验的脚本。须分别记录页面、httpd 和独立存储工具的输入。
- 如 httpd 的组合须整体按 GPL 分发，应先取得相关原创代码及内嵌脚本权利人的兼容授权，或调整集成方式并重新审查。不得把项目的非商业、网络服务公开源码等附加条件套在 GPL 整体上。即使解决了脚本授权，仍须核对原厂目标文件、链接库和下文列出的 milli_httpd 条件。

### 58624 厂商材料

本次复核[华硕源码包](../baseline/README.md)的内层归档。`asuswrt/License` 说明产品含受 GPL 约束的第三方软件并附 GPLv2。`release/src-mtk-7988_7990/router` 链接到 `../src/router`，其中三个 httpd 文件的文件头均允许 GPL 第 2 版或以后版本。该总说明未给出对全部厂商文件的统一再分发授权。

- `router/zlib/zlib.h` 标注 1.2.5，要求保留源码中的声明、标识修改版本、不得歪曲来源。`router/openssl-1.1/LICENSE` 要求同时符合 OpenSSL 和 Original SSLeay 条件。[构建检查](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/src/native.sh) 要求两个安装器直接依赖 `libc.so`、`libgcc_s.so.1`、`libcrypto.so.1.1`、`libz.so.1`。须将实际镜像中的库逐项对应到源码及补丁，核对链接许可、例外与声明义务。
- 对原厂页面、图标、无线固件、预编译驱动和目标文件，需按实际镜像路径列明来源、版本、权利人及允许复制、修改和再分发的条款。对于许可依据不足的文件，先取得明确授权或排除相应交付物。原厂恢复镜像和救援工具继续指向[厂商获取渠道](recovery.md)，本仓不提供副本。

### P8 兼容候选

依据[中心逐包静态记录](https://github.com/ZhiIsland/gs7-center/blob/e4ed165/COMPATIBILITY.md)，rogsoft 固定快照及对应 MTK 包中的虚拟内存 3.1、USB2JFFS 2.2.1 未找到独立的 LICENSE 或 COPYING。该记录只覆盖所查范围。本轮未重新取得 MTK 原包。需分别取得脚本、页面、图标的许可依据，以及 USB2JFFS 中 `bin/ws` 的作者、源码或供应方、依赖清单与二进制分发条件。缺少这些材料时，两者均不进入 P8-02 兼容样例。现有虚拟内存和按插件复制功能继续独立实现，保留原厂 JFFS。

## 70786f5 批次的公开范围

[固件 d71a11a](https://github.com/ZhiIsland/gs7-firmware/commit/d71a11a) 固定[中心 70786f5](https://github.com/ZhiIsland/gs7-center/tree/70786f5f4c16000b5bf5fb836cf3304894a03610)。[四版样本摘要及离线检查](validation.md#p3-至-p6-诊断设置双版本恢复与可选自启)可公开。**四版 TRX、拆出的管理程序、原厂文件和构建卷均不在本次公开范围内。** 构建者按[基线说明](../baseline/README.md)自行向厂商取得指定版本的源码包。恢复镜像另从厂商取得，见[恢复说明](recovery.html)。

两仓的 `LICENSE` 内容一致。仅对权利人有权按该许可授权的独立原创部分，允许非商业免费使用和分享。分享须保留许可全文、来源、署名、版权和第三方声明。发布修改版或将修改版部署为对外网络服务时，还须注明改动、日期、维护方和原项目地址，显著提供可匿名免费取得的完整对应源码，适用部分继续采用同一许可。第三方材料与受上游许可约束的修改分别审查。

### 相对中心 152620d 的变化

| 交付物 | 新增内容和实际去向 |
|---|---|
| 管理程序 | `src/httpd.py` 在原厂 `web.c` 的定时检查中加入 `boot_check.h` 与 `gs_boot_try()`。`center_api.h` 引入 `preferences.h`。`package.h` 增加系统运行时间 1.0 回退脚本，与内存诊断 1.0 一起嵌入 httpd。核对授权时须覆盖两份脚本。 |
| DDNS-Go 安装器 | `tools/ddns_install.c` 引入 `src/autostart.h`。管理程序用 `execve` 调用独立的 `/usr/sbin/gs7-ddns-install auto-boot`。安装器仍链接原厂 libcrypto 和 zlib。启用自启不会把上游客户端打入固件。 |
| 市场及中心页 | 新增 `docs/plugins/uptime-1.0.tar.gz` 和 `uptime-1.1.tar.gz`。逐字节核对两包与 `src/bundle.js` 对应内嵌归档一致，两份脚本分别与 [SDK 源码](https://github.com/ZhiIsland/gs7-center/blob/70786f5f4c16000b5bf5fb836cf3304894a03610/tools/plugin_sdk.py#L184) 的 `UPTIME_V1`、`UPTIME_V11` 一致。生成后的中心页另含原厂模板。 |
| 测试源码 | 中心新增 `tests/autostart.py` 和 `tests/preferences.py`，固件仓新增 `tests/device_fixtures.py`。它们用于验证，不进入四版镜像。 |

两个市场包均只有 `manifest.json` 和 `payload`，没有随包许可全文，清单也未列许可或源码链接。直接转发单个包会遗漏仓库声明。下表摘要对应完整压缩包，可用 `sha256sum center/docs/plugins/uptime-*.tar.gz` 复查。

| 版本 | SHA-256 |
|---|---|
| 1.0 | `411bf8ced7b295e85d903e3cc0b45568e8f5a9813742b88b5370a8f03394a620` |
| 1.1 | `184fe6eaabf66a4954c4de66ea1dd69bd632b7c42261df6372fcfd4588993d22` |

### 还需取得的依据

- [x] **市场下载说明**　[中心 5951ec7](https://github.com/ZhiIsland/gs7-center/blob/5951ec7/PLUGIN_POLICY.md) 已列出运行时间和发布维护方。自研包下载页链接到 70786f5 对应源码，另提供[许可和第三方声明全文](https://github.com/ZhiIsland/gs7-center/blob/5951ec7/docs/GS7-LICENSE.txt)。原安装包保持不变，转发时须另附声明文件。
- [ ] **市场单独分发**　逐一核对作者、权利来源和实际授权范围。下载链接和维护方署名不能替代权属核查。
- [ ] **组合授权**　向新增头文件、两份内嵌脚本与集成代码的权利人取得允许按适用 GPL 条款分发组合的明确依据，或记录其他有效授权及适用范围。独立插件的免费使用许可无法单独证明这项权利。未解决时不分发该组合。
- [ ] **厂商及依赖**　逐项记录原厂模板与图标、驱动、无线固件、预编译目标文件及工具链的来源、版本、许可原文与再分发条款。缺少明确授权的材料由构建者另行取得。对拟交付的每个版本保存链接输入、适用例外、对应源码和可复现构建步骤，按下列清单复核。

## 早期标准版样本的链接关系

样本来自[固件 b9e2826](https://github.com/ZhiIsland/gs7-firmware/tree/b9e282612d09dd31437371fdccb344507aa71883)和[中心 cd7279e](https://github.com/ZhiIsland/gs7-center/tree/cd7279ef3a98d1e2c0ef440afab838609650b4a6/src)，改版 TRX 的 SHA-256 为 `416c82d2982ec5e14e7d7541b1ccbacbc24d21e0e3850a8b86366bef560cafe0`。核对时只读挂载本地构建卷和样本，容器禁网，未运行固件程序。

| 核对对象 | 可复核事实 |
|---|---|
| [华硕源码包](../baseline/README.md) | 在 `release/src-mtk-7988_7990/router/httpd/` 下，`httpd.c`、`web.c` 和 `httpd.h` 文件头第 3–5 行均声明 GPL 第 2 版或以后版本。`httpd.c` 第 23 行起另有 Jef Poskanzer 的 milli_httpd 再分发条件和免责声明。 |
| 原生管理程序 | 中心 `src/httpd.py` 修改构建副本中的 `httpd.c` 与 `web.c`。后者包含 `center_api.h`，继续引入 `package.h` 与 `memrun.h`。中心 `src/native.sh` 重编两个目标文件，按厂商 `httpd/Makefile` 第 129–132、368–370 行所示规则与其余对象链接为同一个 `/usr/sbin/httpd`。中心处理函数随该程序运行。 |
| 运行时依赖 | 基线与改版 httpd 的字节不同，直接动态依赖名称相同，均为 22 项。包括 `libcrypto.so.1.1` 和 `libssl.so.1.1`。构建树 `router/openssl` 指向 `openssl-1.1`，其 `include/openssl/opensslv.h` 第 43 行及目标 libcrypto 版本标识均为 1.1.1t。该目录 `LICENSE` 列有 OpenSSL 和 Original SSLeay 条款。 |
| 页面与插件 | 中心 `src/integrate.py` 以原厂 `Main_RouteStatus_Content.asp` 为模板生成中心页，同时修改菜单和样式、复制图标。内存诊断脚本安装后经独立 shell 运行，但 `package.h` 也内嵌内存诊断 1.0 回退副本，分发 httpd 时须计入这份内容。 |

复核直接依赖时，在隔离环境中按[镜像检查脚本](https://github.com/ZhiIsland/gs7-center/blob/cd7279ef3a98d1e2c0ef440afab838609650b4a6/src/verify-image.py)提取本地样本的根文件系统。分别对基线 `router/aarch64-musl/target/usr/sbin/httpd` 和解包后的 `usr/sbin/httpd` 执行 `readelf -d`，筛选、排序并比较 `NEEDED`。此项不覆盖静态对象、间接依赖或运行时加载的模块。

## 发布前仍须确认

- [ ] 对两个被修改的源文件、引入的头文件和嵌入脚本逐项确认权利人、许可及组合授权。若须按 GPL 整体分发，不得附加非商业限制。核对 [GPLv2 第 2、3、6 节](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html)或实际适用版本，保留上游版权、许可、修改日期、条件与免责声明。
- [ ] 核查全部链接输入及其许可，包括 OpenSSL 1.1.1t 与所选 GPL 版本的兼容性、是否存在适用的链接例外或其他授权。当前仅确认链接事实。原厂已使用同名库不能证明本项目有权再分发。
- [ ] 分别确认原厂页面、图标、驱动及预编译组件的来源和再分发权限。按实际交付物准备对应版本源码、变更、构建与安装脚本和许可文本。不能仅凭厂商下载地址或两仓源码公开认定已履行全部义务。

## P7-11 与 P9-03 增量

固件 4d54809 的 DDNS-Go 安装器额外链接原厂 `libz.so.1`，经固定路径调用原厂 curl，使用原有 CA 文件。镜像不包含上游 DDNS-Go 客户端。用户发起安装时才获取固定版本，客户端按其上游许可使用。发布整包前仍须复核 zlib、curl 及其传递依赖的版本、许可文本与源码交付要求。

可选关闭 UU 的构建重新链接 rc 和 ntp，使用现有厂商目标文件。复现原版字节和限定修改范围不能证明有权分发这些产物。共享库中的能力查询仍保留。该选项也不改变整包分发待审状态。

## P6-08 依赖变化

手动存储工具 `gs7-volume` 增加对原厂 `libcrypto.so.1.1` 的动态依赖，用于审核程序副本的 SHA-256 校验。构建检查比对依赖名单。未随镜像或仓库提供 DDNS-Go 程序，分发前仍须完成上述 OpenSSL 等条款复核。

## 1f2b4d1 批次的代码与许可边界

[固件 1f2b4d1](https://github.com/ZhiIsland/gs7-firmware/tree/1f2b4d1ec164e04728bf78979f69d4b2486828f0) 固定[中心 1f81f78](https://github.com/ZhiIsland/gs7-center/tree/1f81f78cdf7d7eaa5f0887b1a663cd41b9898aa4)。下表根据中心的 `src/native.sh`、`src/httpd.py`、`src/integrate.py` 和项目内的引入关系核对。头文件列包含条件分支，不表示每个函数都进入了产物。下列文件均相对于中心仓。上游程序未随仓库分发。

| 安装位置或变更 | 本批涉及的项目文件 | 仍需核对 |
|---|---|---|
| 原厂 httpd | `src/` 下的 `center_api.h boot_check.h async_memory.h child_fds.h ddns_control.h ddns_ipc.h ddns_spec.h ddns_status.h ddns_upload.h filter_rules.h memrun.h package.h preferences.h schedule.h smart_files.h traffic.h volume_stats.h volume_web.h` | 直接编入修改的 web.c 和 httpd.c，涉及 GPL 条件、内嵌脚本与原厂链接库。组合授权未解决 |
| 原厂管理页及菜单 | `src/` 下的 `center.html center.js bundle.js backup.js filter.js smart.js space.js speed.js traffic.js plot.js`，以及 `icons/` 的 accel、import、monitor、storage、subnet、tools 六张 PNG | 页面依赖原厂模板，逐项确认模板和图标使用及分发权，不随仓库提供原厂页面 |
| gs7-ddns-install | `tools/ddns_install.c` 和 `src/` 下的 `autostart.h child_fds.h ddns_events.h ddns_fetch.h ddns_files.h ddns_ipc.h ddns_service.h ddns_spec.h ddns_versions.h` | 独立程序，核对 libcrypto、zlib、系统运行库及外部下载工具。原包由用户取得 |
| gs7-smart-install 与 gs7-smart-service | `tools/smart_install.c tools/smart_service.c`，共用 `src/smart_files.h`，试运行另含 `child_fds.h filter_rules.h smart_fixture.h smart_service.h` | 安装器和监管程序分别链接 libcrypto，安装器另用 zlib。不得据此分发 SmartDNS、musl 和 libgcc |
| gs7-volume | `tools/volume_probe.c` 和 `src/` 下的 `async_memory.h child_fds.h ddns_files.h ddns_spec.h memrun.h package.h volume_cli.h volume_ddns.h volume_devices.h volume_diag.h volume_stats.h volume_swap.h` | 独立程序，核对 libcrypto、运行库和内嵌的诊断脚本。没有引入 Koolshare 安装脚本或程序 |

本批新增核对 [DDNS-Go v6.18.3 的 MIT 声明](https://github.com/jeessy2/ddns-go/blob/v6.18.3/LICENSE)。两份 Linux ARM64 归档中的 LICENSE 内容一致，SHA-256 为 `3ef2066cf37996a75cdeef1d8aec11984f6e2dde1d9efcdb6fe05d63e07337e8`。保留许可文本仍需同时核对所含依赖。中心后续 [8e7d4fd](https://github.com/ZhiIsland/gs7-center/commit/8e7d4fd) 同步了公开市场的授权附件，未改设备程序。原厂文件、修改后的管理程序及整机镜像仍暂缓分发。

## P1-04 SmartDNS 48.5 运行库来源

本轮只核对独立取得的上游包，不改变固件内容或分发范围。[上游发布流程](https://github.com/pymumu/smartdns/blob/2cfe33407d6effb547759c97b775940f0407ff96/.github/workflows/release.yml#L113-L232)指定 [OpenListTeam 2025-06-12](https://github.com/OpenListTeam/musl-compilers/releases/tag/2025-06-12) 的 `aarch64-linux-musl-cross.tgz`，SHA-256 为 `c909817856d6ceda86aa510894fa3527eac7989f0ef6e87b5721c58737a06c38`。[打包脚本](https://github.com/pymumu/smartdns/blob/2cfe33407d6effb547759c97b775940f0407ff96/package/build-pkg.sh#L119-L180)按依赖选取运行库。

用 `python3 -B tools/check_smart_runtime.py smartdns.1.2026.11.20-0147.aarch64-linux-all.tar.gz aarch64-linux-musl-cross.tgz` 核对两份本地文件。工具先核对整包大小和摘要，再在内存逐字节比较指定成员。不会运行工具链或安装程序。实测两个文件都一致。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| libc.so | 937808 | `dba738c9938219a7e9a6887d8a9230ef6f48312c0f49bfd6a2b92a78f45a939e` |
| libgcc_s.so.1 | 452640 | `75888f6711761ffb9b365b99b71d081576f168262746f3b9224fae2e1a22e139` |

- musl 包含版本字符串 `1.2.2-git-50-gb76f37fd`，可定位到[镜像中的提交及版权说明](https://github.com/ifduyue/musl/blob/b76f37fd5625d038141b52184956fb4b7838e9a5/COPYRIGHT)。需确认补丁并保留完整版权说明。
- 两库包含 `GCC: (GNU) 11.2.1 20211120`。这只能说明编译器标识。仍缺该工具链的对应构建输入和补丁，不能仅凭相邻版本的 [GCC 运行库例外条款](https://github.com/gcc-mirror/gcc/blob/releases/gcc-11.2.0/COPYING.RUNTIME)判定适用。
- 发布流程以 no-shared 构建 OpenSSL 3.5.4，SmartDNS 主程序也包含该版本字符串。分发复核应覆盖[该版本的 Apache 2.0 条款](https://github.com/openssl/openssl/blob/openssl-3.5.4/LICENSE.txt)、声明和实际链接输入。

上述对照确认运行库二进制来源，未证明完整对应源码可重建，也没有获得整机组合分发许可。继续由用户从上游获取程序。
