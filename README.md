# GS7 改版固件

为华硕 ROG 魔盒 GS7 标准版打造的社区固件项目。在原有 ASUSWRT 管理后台加入[软件中心](https://github.com/ZhiIsland/gs7-center)，让你在管理 Wi-Fi 和网络的同一个界面查看路由器负载、检查内存和安装工具。

[查看界面](https://github.com/ZhiIsland/gs7-center#readme) · [浏览插件市场](https://zhiisland.github.io/gs7-center/) · [从源码构建](docs/build.md) · [反馈问题](https://github.com/ZhiIsland/gs7-firmware/issues)

> **目前仅提供开发源码，尚无可供用户刷写的版本。** 已能生成离线测试镜像，尚未验证设备能否接受镜像、正常启动和恢复。日常使用请保留原厂固件。

## 适用机型

| 机型 | 适配情况 |
|---|---|
| 华硕 GS7 标准版 | 基于华硕 3.0.0.6.102_58624 发布的 GPL 源码开发 |
| GS7 Air、Pro、Pro Max 及其他路由器 | 不适用，请勿混用固件 |

## 改版增加了什么？

- **软件中心**　从原有管理菜单直接进入，沿用路由器账号和管理端口。
- **系统工具**　查看 CPU 和内存趋势、JFFS 可用空间、硬件加速模块状态，也能计算 IPv4 子网。
- **在线与离线安装**　可从市场获取内存诊断插件，也可以导入下载好的文件。基本功能无需 U 盘，市场离线时仍可使用已安装的工具。

## 常见问题

**可以直接装在现有华硕后台吗？**
软件中心随固件集成。仅下载插件或复制网页文件无法为原厂后台添加这个菜单。

**能安装 Koolshare 插件吗？**
目前没有通用的 Koolshare 兼容环境。可用项目以[插件市场](https://zhiisland.github.io/gs7-center/)为准。

**在哪里获取原厂固件？**
请使用[华硕 GS7 支持页面](https://rog.asus.com.cn/networking/rog-strix-gs7/helpdesk_bios/)。本地编译的文件可能与原厂文件同名，恢复前应[核对来源和摘要](docs/recovery.md)。

## 参与开发

[构建指南](docs/build.md) · [离线验证结果](docs/validation.md) · [软件中心源码](https://github.com/ZhiIsland/gs7-center) · [贡献指南](CONTRIBUTING.md)

本项目由社区独立维护。上游代码和驱动适用各自的许可条款。
