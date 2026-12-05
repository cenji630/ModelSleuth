<div align="center">

<img src="docs/assets/logo.png" alt="ModelSleuth 模型照妖镜" width="112" height="112" />

# ModelSleuth · 模型照妖镜

**你的 API，真的是你选择的模型吗？**

用少量回答提取模型指纹，识别 LLM API 背后的模型。

[![免费在线检测](https://img.shields.io/badge/免费在线检测-modelsleuth.site-3168f6)](https://modelsleuth.site)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-22c55e)](LICENSE)

[使用文档](docs/README.md) · [方法原理](docs/method.md) · [共建计划](#共建计划) · [English](README.en.md)

</div>

---

https://github.com/user-attachments/assets/22eae703-0969-4221-9e0c-c470a6032046

## 简介

ModelSleuth 是大模型指纹识别与 LLM API 检测工具，通过选择与排序题的回答偏好提取行为指纹，联合多题证据比对候选模型，辅助发现中转站模型替换、假模型与 API 注水。

**[免费在线检测 · modelsleuth.site](https://modelsleuth.site)**：自带 API Key，10 道题即可发起一次模型比对，无需安装或自行建库。检测服务免费，API 调用消耗自己的额度。

采集、建库、检测、评估与校准代码开源。在线站点的正式题库和参考指纹保持私有，减少题目被识别、硬编码或针对性路由的机会；仓库提供一道例题，支持自由扩展自己的题库。

## 特性

- **可持续扩展的题库**：自由设计新题、扩充候选选项、调整选择数量，持续积累自己的指纹题库。
- **灵活的题型设计**：题目内容、表达方式、候选规模与选择数量均可自定义，不同设计可在同一题库中组合使用，持续探索新的区分信号。
- **检测成本可控**：每题回答一次即可对全库评分。请求数由题目数量决定，全部候选的比较在本地完成。
- **单题承载更多信息**：一次回答保留多个选择及其顺序，通过排序分布刻画偏好，再联合多题证据识别模型。
- **跨厂商接入**：只需可见文本输出，支持 OpenAI Chat Completions、Responses、Anthropic Messages、Gemini，以及 OpenRouter 和兼容网关；支持 SSE。
- **从实验到日常检测**：采集、提取、建库、检测、评估与校准独立运行，配合异常重试、并发限速和断点续采，可接入自己的脚本与流水线。
- **每一步都能分析**：完整候选分布、逐题结果和混淆矩阵，帮助定位难分模型、优化题目，并通过可选校准改善置信度估计。

实验中，**10 道题、每个模型每题 8 条参考**已能取得良好的区分效果，可作为建库起点。置信度校准建议使用更多参考，并通过独立测试验证。

## 快速开始

需要 Python 3.10+。在仓库根目录安装并运行离线演示：

```bash
python -m pip install -e .
sleuth demo --suite examples/suite.json --output-dir artifacts/demo
```

运行合成数据演示，查看建库、评估和校准产物。仓库附一道格式例题；正式检测请准备自己的题库和模型参考。

## 检测流程

准备题库和 API 配置，分别采集至少两个可信模型：

```bash
export MODEL_API_KEY='YOUR_API_KEY'

sleuth collect --suite private/suite.json --config private/model-a.json --name model-a --repeats 8 --output-dir artifacts/refs
sleuth collect --suite private/suite.json --config private/model-b.json --name model-b --repeats 8 --output-dir artifacts/refs

sleuth train --suite private/suite.json --refs 'artifacts/refs/*.json' --output artifacts/bank.json
sleuth detect --bank artifacts/bank.json --config private/target.json --output-dir artifacts/check-01
```

API 模板位于 [examples](examples)，统一使用 medium 推理。配置方法、参数兼容性和完整操作步骤见 [使用指南](docs/workflow.md)。按自己的识别需求设计题库、采集参考并建立模型库。

## 文档

| 文档                                | 内容                           |
| ----------------------------------- | ------------------------------ |
| [使用指南](docs/workflow.md)        | 采集、续采、建库、检测与评估   |
| [API 配置](docs/api.md)             | 接口、认证、推理参数与流式响应 |
| [数据格式](docs/data.md)            | 题目、答案提取与输出文件       |
| [统计方法](docs/method.md)          | 指纹拟合与多题汇总             |
| [概率校准](docs/calibration.md)     | 嵌套留出、温度拟合与验证       |
| [常见问题](docs/troubleshooting.md) | 失败重试与恢复                 |
| [开发指南](docs/development.md)     | Python 接口、测试与构建        |

## 结果说明

检测比较的是已收录的候选模型，未收录模型也会被匹配到已有候选。概率表示回答的相对匹配程度；跨服务商或推理配置使用时，建议单独验证。目标接口可以看到检测题目，选择性路由仍可能影响结果。

## 共建计划

我们希望和大家一起收录更多模型、探索更有区分度的题目，持续验证不同渠道与推理设置下的检测效果，让模型指纹检测更准确、更实用。欢迎提供可信模型的采样支持、反馈复测结果与难分案例，或参与题目设计、接口适配、统计方法和文档改进。也欢迎提出希望优先支持的模型与使用场景，一起完善题库、参考指纹和检测工具。

**QQ 交流群：1083047421** · 扫码或搜索群号加入。

<img src="docs/assets/qq-group.jpg" alt="ModelSleuth 项目交流群二维码，QQ群号 1083047421" width="260" />

觉得有用，欢迎点个 **Star**，让更多人找到模型照妖镜。

## 致谢

[lm-detector](https://github.com/Ikaleio/lm-detector) · [ModelTrace](https://github.com/xqy2006/ModelTrace)

## 许可

[MIT](LICENSE) · [贡献指南](CONTRIBUTING.md)

## Star 趋势

<a href="https://www.star-history.com/#cenji630/ModelSleuth&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=cenji630/ModelSleuth&amp;type=date&amp;theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=cenji630/ModelSleuth&amp;type=date" />
    <img alt="ModelSleuth Star History" src="https://api.star-history.com/chart?repos=cenji630/ModelSleuth&amp;type=date" width="800" />
  </picture>
</a>
