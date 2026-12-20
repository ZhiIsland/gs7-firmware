# GS7 标准版 58624 离线基线

适用华硕 GS7 标准版 3.0.0.6.102_58624。这里只提供构建环境和脚本。华硕 GPL 包、工具链、厂商预编译组件和生成的镜像均由使用者在本地取得，分发须遵守各自许可。

## 准备与执行

仓库需要包含已初始化的 `center` 子模块。宿主需有 Bash、Docker、curl、shasum、unzip 和 xz。构建容器使用 Linux AMD64，限制为 8 核、10 GiB 内存。非 x86 主机需支持运行 AMD64 容器及厂商工具。使用独立的 Docker 环境，避免同名本地标签被替换。

在本目录运行 `bash prepare.sh`。脚本校验两个源包的 SHA-256，创建工具镜像，向新卷 `gs7-58624-validation` 解包，然后在禁网容器中执行 `make GS7`。最后只读挂载卷，调用 `../center/src/verify-image.py` 检查镜像，输出 `GS7_BASE_SHA256`。核对本次基线来源和结果后，可把这个值作为后续改版构建的环境变量。脚本检测到同名卷就会退出，失败时保留卷供排查。不要并发运行。

## 来源和限制

- [华硕 GS7 GPL 包](https://dlcdnets.asus.com/pub/ASUS/wireless/GS7/GPL_GS7_300610258624.zip) 提供设备源码、内核配置、设备树和部分预编译驱动。厂商文档指定的工具链未随包提供。
- [OpenWrt 21.02.7 SDK](https://downloads.openwrt.org/releases/21.02.7/targets/mediatek/mt7622/) 仅用于提取 AArch64 GCC 8.4.0、musl 工具链和宿主库。设备配置沿用华硕 GS7。没有验证工具链补丁与厂商一致。
- 旧环境曾分步编译并续编成功。全新卷流程已在本地及 [Actions](https://github.com/ZhiIsland/gs7-firmware/actions/runs/50503831042) 完成，样本[存在差异](../docs/baseline-differences.md)。软件源、基础镜像和构建时间可能影响产物。校验结构和摘要无法证明厂商签名、升级兼容性、恢复能力或实机启动。仅供离线研究。
