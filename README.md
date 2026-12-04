# ModelSleuth · 模型照妖镜

**接口说它是谁，让回答自己作证。**

通过模型回答识别 LLM API 的实际响应来源。用可信接口建立指纹库，再用少量选择与排序题检测目标接口，一次返回全库候选的匹配概率分布。

**题库自由扩展，题型丰富多样，少量回答提取模型指纹。**

[在线免费检测](https://modelsleuth.site) · [English](README.en.md) · [使用文档](docs/README.md) · [加入共建](#共建计划)

## 先试一次，让模型回答

**[modelsleuth.site →](https://modelsleuth.site)**

不用安装、不用自己建库，填入 API 地址和 Key，选择模型即可开始。通过 10 道题的回答指纹，与已收录模型逐一比对，实时查看检测进度，看看接口背后的行为是否与标称模型相符。也可以按中转站地址查看社区自愿公开的检测记录。

网站免费提供检测服务；调用你的 API 会消耗该 Key 的额度，提交前可查看费用估算。

**方法开放，检测题目保密。** 本仓库开放采集、答案提取、建库、检测、评估和校准代码，并提供一道格式例题。在线站点使用的正式题库和参考指纹保持私有，减少题目被提前收集、硬编码答案或识别后选择性路由的机会。目标接口仍能看到收到的请求，私有题库不能完全杜绝针对检测的规避。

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

~~~bash
python -m pip install -e .
sleuth demo --suite examples/suite.json --output-dir artifacts/demo
~~~

运行合成数据演示，查看建库、评估和校准产物。仓库附一道格式例题；正式检测请准备自己的题库和模型参考。

## 检测流程

准备题库和 API 配置，分别采集至少两个可信模型：

~~~bash
export MODEL_API_KEY='YOUR_API_KEY'

sleuth collect --suite private/suite.json --config private/model-a.json --name model-a --repeats 8 --output-dir artifacts/refs
sleuth collect --suite private/suite.json --config private/model-b.json --name model-b --repeats 8 --output-dir artifacts/refs

sleuth train --suite private/suite.json --refs 'artifacts/refs/*.json' --output artifacts/bank.json
sleuth detect --bank artifacts/bank.json --config private/target.json --output-dir artifacts/check-01
~~~

API 模板位于 [examples](examples)，统一使用 medium 推理。配置方法、参数兼容性和完整操作步骤见 [使用指南](docs/workflow.md)。按自己的识别需求设计题库、采集参考并建立模型库。

## 文档

| 文档 | 内容 |
| --- | --- |
| [使用指南](docs/workflow.md) | 采集、续采、建库、检测与评估 |
| [API 配置](docs/api.md) | 接口、认证、推理参数与流式响应 |
| [数据格式](docs/data.md) | 题目、答案提取与输出文件 |
| [统计方法](docs/method.md) | 指纹拟合与多题汇总 |
| [概率校准](docs/calibration.md) | 嵌套留出、温度拟合与验证 |
| [常见问题](docs/troubleshooting.md) | 失败重试与恢复 |
| [开发指南](docs/development.md) | Python 接口、测试与构建 |

## 结果说明

检测比较的是已收录的候选模型，未收录模型也会被匹配到已有候选。概率表示回答的相对匹配程度；跨服务商或推理配置使用时，建议单独验证。目标接口可以看到检测题目，选择性路由仍可能影响结果。

## 共建计划

**让更多模型有指纹，让每一次检测更有依据。**

我们希望和大家一起扩充模型覆盖、探索更有区分度的题型，并持续验证真实调用环境下的效果。你可以参与：

- **扩充参考**：提供可信官方来源的采样支持，帮助收录更多模型与版本。
- **独立验证**：反馈复测结果、容易混淆的模型，以及不同渠道和推理设置下的变化。
- **改进题目与工具**：一起研究区分信号、概率校准、API 兼容性和使用体验。

欢迎使用者、开发者和模型爱好者加入 **ModelSleuth 项目交流群**，交流检测结果、提出建议，或参与参考采集。私有题目与原始参考通过维护者协调，反馈时请隐去 API Key 等凭证。

**QQ 群：1083047421** · 扫码加入，或在 QQ 中搜索群号。

<img src="docs/assets/qq-group.jpg" alt="ModelSleuth 项目交流群二维码，QQ群号 1083047421" width="320" />

也可以前往 [网站共建区域](https://modelsleuth.site/about#community) 查看入口。喜欢这个项目，欢迎点一个 **Star**，让更多人找到它。

## 致谢

[lm-detector](https://github.com/Ikaleio/lm-detector) · [ModelTrace](https://github.com/xqy2006/ModelTrace)

## 许可

[MIT](LICENSE) · [贡献指南](CONTRIBUTING.md)
