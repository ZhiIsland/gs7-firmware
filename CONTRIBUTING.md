# 参与固件开发

固件构建、型号适配和离线验证问题请到[本仓 Issues](https://github.com/ZhiIsland/gs7-firmware/issues)。软件中心页面、插件和市场问题请到[中心仓](https://github.com/ZhiIsland/gs7-center/issues)。

- 先核对具体型号、软件版本和[构建指南](docs/build.md)，提供可复现的最小步骤。日志应去掉设备标识、地址、凭据和本机私有路径。
- 变更构建逻辑时请附基线来源、子模块提交、实际测试平台和差异摘要。不要提交厂商包、镜像、私有配置或完整编译日志。
- 提交前执行 `python3 tests/integration.py` 和 `python3 -B tests/test_compare_builds.py`。实机结果与离线结果分开记录。
- 项目计划见[工程手册](https://github.com/ZhiIsland/gs7-center/tree/main/handbook)。不要求贡献者在日常使用的设备上试刷。
