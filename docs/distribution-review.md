# P1-04 · 软件中心与 httpd 组合分发核对

**尚未确认整机镜像的再分发权限。** 本页记录一份 GS7 标准版 58624 离线样本的技术关系，供核对[本仓许可](../LICENSE)、[第三方声明](../NOTICE.md)和[中心许可](https://github.com/ZhiIsland/gs7-center/blob/cd7279ef3a98d1e2c0ef440afab838609650b4a6/LICENSE)时使用。

## 已查证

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
