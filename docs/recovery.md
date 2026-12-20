# GS7 标准版升级与恢复核对

**已核对 GS7 手册、官方固件与救援工具，尚未演练恢复。** 适用中国区 GS7 标准版 3.0.0.6.102_58624，不适用于 Air、Pro 或 Pro Max。恢复出厂设置会重置配置，无法据此证明固件已回退。

## 用浏览器选文件核对

1. 从本仓的[核对页面](recovery.html)下载原始文件，保存为 `recovery.html`。请使用可信的仓库副本，在电脑上用新版 Edge 或 Chrome 打开。无需连接路由器。
2. 点「选择文件核对」，最多一次选 8 个文件。优先选择官方下载的两个压缩包和从原厂包中解压的固件。也能核对单独解压出的救援工具，无需运行它。
3. 逐项核对文件类型。如果出现红色提示，请勿使用对应文件。名称相同的改版固件也不能用来恢复。文件名有变化但内容一致时，请先核实来源。

网页只在浏览器本地比较完整文件的字节数和 SHA-256，不解压、不上传。它按内容列出本次匹配的原厂固件压缩包、解压后的固件和救援工具压缩包。重复文件只算一项，每次选择都会重置清单。单独的安装程序可以核对，但不会代替救援工具压缩包。三项均匹配仍需核对机型和来源，无法预测刷写结果。需要检查压缩包内的文件和目录结构时，使用下方命令行工具。

## 原厂文件

2026-12-19 查阅 [ROG 魔盒固件页](https://rog.asus.com.cn/networking/rog-strix-gs7/helpdesk_bios/)与[工具页](https://rog.asus.com.cn/networking/rog-strix-gs7/helpdesk_download/)。从华硕下载站读取两个 ZIP，计算的 SHA-256 均与 GS7 官方目录相符。没有执行工具、上传镜像或将文件收入仓库。

| 官方目录 | 压缩包及字节数 | ZIP SHA-256 |
|---|---|---|
| [GS7 固件](https://www.asus.com.cn/support/api/product.asmx/GetPDBIOS?website=cn&model=GS7)，2026-10-20 | `FW_GS7_300610258624.zip` · 71,997,969 | `f7a2d5f55b8cc6c884aa5b9e17e12759ec7c88b776c2adc37f39e18eee79e90e` |
| [Windows 11 x64](https://www.asus.com.cn/support/api/product.asmx/GetPDDrivers?website=cn&model=GS7&osid=52) 和 [Windows 10 x64](https://www.asus.com.cn/support/api/product.asmx/GetPDDrivers?website=cn&model=GS7&osid=45) 救援模式 2.1.0.3 | `Rescue_2103.zip` · 1,315,130 | `474e81da30e3ccf419e2ffab27f7c2309017bbf1472ada85bf15c8faa411a30f` |

- 官方 ZIP 内的 `GS7_3.0.0.6_102_58624-g130c8bd_514-g99923_M7EE.trx` 为 72,010,844 字节。本次实测其 SHA-256 为 `82e456c1698a76efe85dc460badb5f0d4bf04cc9f7e0f2e4db24801036c3d653`。本地 GPL 构建可能产生同名文件，摘要见[离线记录](validation.md)。恢复材料应单独保存，只采用官方固件包中的文件。
- GS7 工具目录返回的救援工具链接含 `GT-AX6000`，压缩包内为 `Rescue_2103/Rescue.exe`。此目录名仅涉及工具，固件仍须匹配 GS7。压缩包中的安装程序为 1,834,959 字节，本地测得 SHA-256 为 `42addb742d88afbdac8fe60b74a7820a6bcf0d9da763ef88cd1fa971e8916c6e`。未运行安装程序。

## P1-03 本地只读核验

从上方 GS7 官方目录取得两个 ZIP，保存在仓库外。在固件仓根目录运行以下命令，替换文件路径。

```sh
python3 -B tools/check_recovery.py /path/to/FW_GS7_300610258624.zip /path/to/Rescue_2103.zip
```

若另有已解压的待用文件，在命令末尾加 `--trx /path/to/firmware.trx`。工具读取本地普通文件，先核对固件 ZIP 的大小和 SHA-256，再在内存中读取唯一的 TRX 条目，核对条目名、大小和 SHA-256。救援工具同样核对整个 ZIP、目录结构及其中的 Rescue.exe。可用 `--exe /path/to/Rescue.exe` 再核对单独解压的副本。它不会联网、写出解压文件、执行程序或访问路由器。

所有指定文件匹配才返回 0。核验失败时停止使用这组文件，按官方目录复核型号和版本。已知本地构建会单独提示，其他同名但内容不同的文件也会被拒绝。通过只说明与本页记录一致，不能代替签名验证或恢复演练。

## P1-03 · GS7 手册与恢复条件

[华硕 GS7 手册目录](https://www.asus.com.cn/support/api/product.asmx/GetPDManual?website=cn&model=GS7)提供[完整手册 C26442](https://dlcdnets.asus.com.cn/pub/ASUS/wireless/GS7/C26442_ROG_STRIX_GS7_UM_V1_WEB.pdf?model=GS7)和[快速指南 C25495](https://dlcdnets.asus.com.cn/pub/ASUS/wireless/GS7/C25495_GS7_QSG_PRINT.pdf?model=GS7)。以下页码指完整手册。

- **第 6–7 页**区分 WPS、Reset、2.5G LAN 和 WAN。电源指示灯慢闪表示救援模式，常亮表示设备就绪。请对照手册中的图辨认电源灯和按键。
- **第 21 页**直接链接[常规升级](https://www.asus.com.cn/support/faq/1008000/)、[救援模式](https://www.asus.com.cn/support/faq/1000814/)、[升级失败排查](https://www.asus.com.cn/support/faq/1030652/)和[配置备份](https://www.asus.com.cn/support/faq/1001376/)。这些说明沿用通用示例。
- **配置备份**应保存在本地受保护的位置。华硕提醒，勾选删除密码后导出的配置可能导致原密码无法登录。请勿将脱敏副本作为唯一恢复备份，勿将配置文件提交到仓库。准备好手动重建联网设置所需的资料。

### 设备所有者核对原厂恢复时使用

仅适用于升级失败或固件异常后的原厂恢复。正常升级按常规升级说明执行。救援工具可用不代表支持第三方镜像。若正常管理页拒绝开发样本，请停止，不要改用救援模式强刷。

1. 先在 Windows 电脑离线备好按型号核对的官方 ZIP、解压的官方 TRX 和 Firmware Restoration，记录网卡原有配置。厂商示例用网线直连 LAN，电脑 IPv4 设为 `192.168.1.10`，掩码 `255.255.255.0`。这是恢复时的电脑地址，与日常路由器管理地址分开。
2. 仅在确定更新已经失败且没有写入进行时，按华硕救援说明执行。厂商指引为断电后按住 Reset 再接通电源，观察电源灯慢闪再松开。未见对应灯态或工具不能识别时先核对型号、网卡和网线。没有确认 GS7 必须使用特定编号的 LAN 口。
3. 只选与机型匹配的已解压原厂固件。开始恢复后保持供电和有线连接，等设备完成重启。恢复电脑原有网卡配置，再检查版本、登录、DHCP、WAN 和无线。工具提示成功仍需检查设备实际状态。

上述步骤来自厂商资料，未在 GS7 实测。未核实 macOS 救援工具。58624 发布说明没有确认同版重刷、降级、第三方镜像签名要求或救援模式接受范围。

## 实机前清单

- [ ] 核实机身型号、地区、当前版本及厂商针对该型号的救援步骤和回退限制。不能确认时保留离线测试范围。
- [ ] 准备独立测试机、有线电脑、备用网络和稳定供电。离线保存已核对的官方包、工具及私密配置备份。
- [ ] 另行取得设备操作授权后，先演练原厂恢复，记录工具识别、恢复耗时、重启版本、管理登录、DHCP、WAN 和无线结果。失败即停止并联系厂商，公开记录须脱敏。
