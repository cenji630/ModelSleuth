# 贡献指南

欢迎提交问题、文档改进和 Pull Request。错误报告请附上复现步骤、Python 版本、相关配置及脱敏后的响应示例。

## 开发检查

~~~bash
python -m pip install -e '.[dev]'
ruff check .
ruff format --check .
pytest -q
python -m build
~~~

## 提交建议

- 新增功能或修复异常时，补充相应测试。
- API 适配使用合成响应和 httpx.MockTransport，覆盖 JSON、SSE 和错误状态。
- 命令、数据字段或评分行为变化时同步更新文档。
- 提交说明简述问题、改动及验证方式。
- 示例与测试使用占位配置和合成数据。

模块结构和 Python 接口见[开发指南](docs/development.md)。
