<div align="center">
  <img src="docs/logo.svg" alt="GS7 Firmware" width="104" height="104">
  <h1>GS7 Firmware</h1>
  <p><strong>为华硕 GS7 标准版打造的社区固件 · 在 ASUSWRT 中集成软件中心</strong></p>
  <p>
    <a href="https://github.com/ZhiIsland/gs7-firmware/actions/workflows/ci.yml"><img alt="GitHub Actions" src="https://github.com/ZhiIsland/gs7-firmware/actions/workflows/ci.yml/badge.svg"></a>
    <img alt="ASUSWRT 58624" src="https://img.shields.io/badge/ASUSWRT-58624-3864af?style=flat">
    <img alt="ARM64" src="https://img.shields.io/badge/MTK-ARM64-7953bc?style=flat">
    <img alt="开发预览" src="https://img.shields.io/badge/status-preview-e42a50?style=flat">
    <a href="LICENSE"><img alt="非商业源码共享许可" src="https://img.shields.io/badge/license-NC%20Share--Alike-0d7964?style=flat"></a>
  </p>
  <p><a href="https://github.com/ZhiIsland/gs7-center">软件中心</a> &nbsp; · &nbsp; <a href="https://zhiisland.github.io/gs7-center/">插件市场</a> &nbsp; · &nbsp; <a href="docs/build.md">编译指南</a> &nbsp; · &nbsp; <a href="https://github.com/ZhiIsland/gs7-firmware/issues">问题反馈</a></p>
</div>

![软件中心首页和资源监控窗口，使用模拟设备数据](docs/showcase.png)

## 项目特色

- **熟悉的管理界面**　在原有菜单中加入软件中心，保留 ASUSWRT 的登录方式和管理端口。
- **内置实用工具**　查看 CPU 和内存趋势、检查 JFFS 空间与硬件加速状态，直接打开路由表和网络日志。
- **按需扩展**　从[插件市场](https://zhiisland.github.io/gs7-center/)获取内存诊断与个人监控面板。软件中心无需外置存储，启动时不等待市场连接。

- **动态解析**　在原 HTTPS 后台在线安装或选择本地 DDNS-Go 压缩包，配置 DNSPod 或 Cloudflare，手动启停、查看报告和卸载。
- **可选精简**　[构建选项](docs/optimization.md)支持紧凑布局和关闭 UU 游戏加速。默认保留原厂 UU 功能。未验证实机性能收益。
- **可选存储与紧凑布局**　[USB 目录与交换空间](https://github.com/ZhiIsland/gs7-center/blob/main/handbook/reference/usb.md)均需明确启用。[紧凑布局](docs/optimization.md)保留原有功能，实际性能请按[采样指南](docs/benchmark.md)验证。

## 支持机型与下载

| 机型 | 基础固件 | 当前状态 |
|---|---|---|
| 华硕 ROG 魔盒 GS7 标准版 | 3.0.0.6.102_58624 | 开发预览，仅提供源码 |
| GS7 Air、Pro、Pro Max | — | 不支持 |

> **暂无可刷写的固件下载。** 上图为软件中心的模拟界面。现有镜像只做了离线检查，尚未完成实机启动与恢复验证。请勿将自行编译的文件当作官方恢复镜像。

[华硕官方固件](https://rog.asus.com.cn/networking/rog-strix-gs7/helpdesk_bios/) · [离线核对页面](docs/recovery.html) · [恢复文件说明](docs/recovery.md) · [查看验证范围](docs/validation.md) · [实机验收表](docs/acceptance.md)

## 获取源码

```sh
git clone --recurse-submodules https://github.com/ZhiIsland/gs7-firmware.git
cd gs7-firmware
```

克隆时会一并获取配套的软件中心版本。构建环境、华硕 GPL 源码和工具链的准备方法见[编译指南](docs/build.md)。

## 常见问题

**原厂固件能单独安装软件中心吗？** 软件中心需要随固件集成。市场里的插件只能在已集成软件中心的环境中安装。

**能直接使用 Koolshare 插件吗？** 暂不支持。详见[插件兼容性说明](https://github.com/ZhiIsland/gs7-center/blob/main/COMPATIBILITY.md)。

## 项目计划

当前优先验证固件能否从干净环境重复构建，以及设备出现故障时如何恢复。之后再完善插件升级、回滚和 ddns-go 支持。

[查看项目计划与进度](https://github.com/ZhiIsland/gs7-center/blob/main/ROADMAP.md)

## 参与项目

欢迎[反馈问题](https://github.com/ZhiIsland/gs7-firmware/issues)或阅读[贡献指南](CONTRIBUTING.md)。本项目由社区独立维护，上游代码和驱动适用各自的许可条款。

## 授权与安全

**非商业使用免费，禁止商用。** 自研部分采用 [GS7 非商业源码共享许可 1.0](LICENSE)。发布二次开发版本或对外提供修改版网络服务时，必须免费公开对应源码、保留署名并沿用相同许可。个人非商业自用的未发布修改无需公开。

本项目采用源码可用许可。第三方组件和受 GPL 约束的部分遵循各自许可。这份许可不授权直接分发整机镜像。

[第三方与品牌声明](NOTICE.md) · [使用风险](DISCLAIMER.md) · [私密报告漏洞](SECURITY.md) · [社区准则](CODE_OF_CONDUCT.md)
