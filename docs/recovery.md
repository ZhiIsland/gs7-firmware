# GS7 标准版升级与恢复核对

**P1 仅完成官方文件核对，尚未演练恢复。** 适用中国区 GS7 标准版 3.0.0.6.102_58624，不适用于 Air、Pro 或 Pro Max。恢复出厂设置会重置配置，无法据此证明固件已回退。

## 原厂文件

2026-12-19 查阅 [ROG 魔盒固件页](https://rog.asus.com.cn/networking/rog-strix-gs7/helpdesk_bios/)与[工具页](https://rog.asus.com.cn/networking/rog-strix-gs7/helpdesk_download/)。从华硕下载站读取两个 ZIP，计算的 SHA-256 均与 GS7 官方目录相符。没有执行工具、上传镜像或将文件收入仓库。

| 官方目录 | 压缩包及字节数 | ZIP SHA-256 |
|---|---|---|
| [GS7 固件](https://www.asus.com.cn/support/api/product.asmx/GetPDBIOS?website=cn&model=GS7)，2026-10-20 | `FW_GS7_300610258624.zip` · 71,997,969 | `f7a2d5f55b8cc6c884aa5b9e17e12759ec7c88b776c2adc37f39e18eee79e90e` |
| [Windows 11 x64](https://www.asus.com.cn/support/api/product.asmx/GetPDDrivers?website=cn&model=GS7&osid=52) 和 [Windows 10 x64](https://www.asus.com.cn/support/api/product.asmx/GetPDDrivers?website=cn&model=GS7&osid=45) 救援模式 2.1.0.3 | `Rescue_2103.zip` · 1,315,130 | `474e81da30e3ccf419e2ffab27f7c2309017bbf1472ada85bf15c8faa411a30f` |

- 官方 ZIP 内的 `GS7_3.0.0.6_102_58624-g130c8bd_514-g99923_M7EE.trx` 为 72,010,844 字节。本次实测其 SHA-256 为 `82e456c1698a76efe85dc460badb5f0d4bf04cc9f7e0f2e4db24801036c3d653`。本地 GPL 构建可能产生同名文件，摘要见[离线记录](validation.md)。恢复材料应单独保存，只采用官方固件包中的文件。
- GS7 工具目录返回的救援工具链接含 `GT-AX6000`，压缩包内为 `Rescue_2103/Rescue.exe`。此目录名仅涉及工具，固件仍须匹配 GS7。

## P1-03 本地只读核验

从上方 GS7 官方目录取得两个 ZIP，保存在仓库外。在固件仓根目录运行以下命令，替换文件路径。

```sh
python3 -B tools/check_recovery.py /path/to/FW_GS7_300610258624.zip /path/to/Rescue_2103.zip
```

若另有已解压的待用文件，在命令末尾加 `--trx /path/to/firmware.trx`。工具读取本地普通文件，先核对固件 ZIP 的大小和 SHA-256，再在内存中读取唯一的 TRX 条目，核对条目名、大小和 SHA-256。救援工具核对整个 ZIP。它不会联网、写出解压文件、执行程序或访问路由器。

所有指定文件匹配才返回 0。核验失败时停止使用这组文件，按官方目录复核型号和版本。已知本地构建会单独提示，其他同名但内容不同的文件也会被拒绝。通过只说明与本页记录一致，不能代替签名验证或恢复演练。

## 升级与恢复边界

1. [华硕常规升级说明](https://www.asus.com.cn/support/faq/1008000/)支持管理界面在线更新或手动上传解压后的对应型号固件。更新期间保持供电。华硕提示部分必要版本可能联网自动升级。
2. [华硕救援模式说明](https://www.asus.com.cn/support/faq/1000814/)将 Firmware Restoration 用于更新失败等异常情况，通用示例采用 RT-AC68U、有线网络和 Windows 工具。GS7 的具体端口、网卡设置、按键时序和灯态仍需逐项确认。未核实 macOS 工具。
3. 58624 发布说明未确认同版重刷、降级、第三方镜像签名要求或救援模式接受范围。不能从版本列表、完整性校验或工具上架推断支持这些操作。

## 实机前清单

- [ ] 核实机身型号、地区、当前版本及厂商针对该型号的救援步骤和回退限制。不能确认时保留离线测试范围。
- [ ] 准备独立测试机、有线电脑、备用网络和稳定供电。离线保存已核对的官方包、工具及私密配置备份。
- [ ] 另行取得设备操作授权后，先演练原厂恢复，记录工具识别、恢复耗时、重启版本、管理登录、DHCP、WAN 和无线结果。失败即停止并联系厂商，公开记录须脱敏。
