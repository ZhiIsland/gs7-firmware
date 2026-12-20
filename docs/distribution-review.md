# P1-04 · 软件中心与 httpd 组合分发核对

**尚未确认整机镜像的再分发权限。** 本页按构建批次记录 GS7 58624 的集成关系与分发范围，供核对[本仓许可](../LICENSE)、[第三方声明](../NOTICE.md)和[中心许可](https://github.com/ZhiIsland/gs7-center/blob/70786f5f4c16000b5bf5fb836cf3304894a03610/LICENSE)时使用。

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
