# 使用指南

## 1. 安装

需要 Python 3.10+，在仓库根目录执行：

~~~bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
~~~

Windows 使用 .venv\Scripts\activate。先运行本地合成数据演示：

~~~bash
sleuth demo --suite examples/suite.json --output-dir artifacts/demo
~~~

## 2. 准备题库与接口

复制例题和 API 模板：

~~~bash
mkdir -p private
cp examples/suite.json private/suite.json
cp examples/openai-chat.json private/model-a.json
cp examples/openai-chat.json private/model-b.json
cp examples/openai-chat.json private/target.json
~~~

编辑 suite.json 添加自己的题目；修改三份 API 配置的 endpoint、model 和 api_key_env。不同协议可从 [examples](../examples) 选择对应模板。模板使用 medium 推理。

~~~bash
export MODEL_API_KEY='YOUR_API_KEY'
sleuth validate --suite private/suite.json --config private/model-a.json
~~~

题库字段和答案格式见[数据格式](data.md)，服务商参数见 [API 配置](api.md)。

## 3. 采集参考

分别对可信模型采集：

~~~bash
sleuth collect --suite private/suite.json --config private/model-a.json --name model-a --repeats 8 --output-dir artifacts/refs
sleuth collect --suite private/suite.json --config private/model-b.json --name model-b --repeats 8 --output-dir artifacts/refs
~~~

--name 是本地标签；config.model 是发送给 API 的模型 ID。标签以字母或数字开头，可包含点、下划线和连字符。不同推理档位或量化版本可分别命名。

--repeats 表示每题的有效参考数。十题、每题八条参考，每模型需要八十次成功请求。采集会检查响应完成状态与答案格式。

### 并发与重试

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| --workers | 3 | 并发请求数 |
| --interval | 1 | 请求开始的最小间隔，单位秒 |
| --retries | 2 | 每个缺失槽位的额外重试次数 |
| --timeout | 180 | HTTP 操作超时，单位秒 |

限速在一次命令内共享。额度或并发限制较紧时，可使用 --workers 1 --interval 2。

### 断点续采

原命令加 --resume，可补齐缺失回答；提高 --repeats 可增采：

~~~bash
sleuth collect --suite private/suite.json --config private/model-a.json --name model-a --repeats 16 --output-dir artifacts/refs --resume
~~~

已有有效回答会保留。修改题目、模型、请求参数或 dataset 时，使用新的输出目录。

## 4. 建库

~~~bash
sleuth train --suite private/suite.json --refs 'artifacts/refs/*.json' --output artifacts/bank.json
~~~

至少两个候选模型，每模型每题至少两条参考。同一模型的各题参考数须一致，不同模型之间可以不同。默认正则强度 --strength 16，详见[统计方法](method.md)。

## 5. 检测

~~~bash
sleuth detect --bank artifacts/bank.json --config private/target.json --output-dir artifacts/check-01
~~~

每题请求一次，全部完成后输出最佳候选、完整分布、逐题分布和提取答案。每轮检测使用新的输出目录；未完成的检测加 --resume 继续。

对保存的回答重新评分：

~~~bash
sleuth score --bank artifacts/bank.json --answers artifacts/check-01/run.json --output artifacts/rescored.json
~~~

score 在本地评分，支持“题目 ID → 回答字符串”的 JSON。

## 6. 独立评估

使用新的 dataset 标签，重新采集有已知来源的测试回答；--name 与库中标签保持一致：

~~~bash
sleuth collect --suite private/suite.json --config private/model-a.json --name model-a --repeats 20 --dataset heldout-test --output-dir artifacts/tests
sleuth collect --suite private/suite.json --config private/model-b.json --name model-b --repeats 20 --dataset heldout-test --output-dir artifacts/tests
sleuth evaluate --bank artifacts/bank.json --tests 'artifacts/tests/*.json' --output artifacts/evaluation.json
~~~

每模型相同 repeat 的逐题回答组成一次测试。报告包含组合与单题指标、混淆情况、标签覆盖及不完整组合。完全没有成功回答的槽位需结合采集摘要中的 missing 检查。

评估会拒绝与建库参考重叠的样本 ID。选题和调参完成后，使用新采集的测试回答评估最终效果。

## 7. 可选校准

~~~bash
sleuth calibrate --bank artifacts/bank.json --refs 'artifacts/refs/*.json' --output-dir artifacts/calibration
sleuth detect --bank artifacts/bank.json --config private/target.json --calibration artifacts/calibration/calibration.json --output-dir artifacts/check-02
~~~

默认四折校准需要每模型每题至少八条参考。校准通过后可用于检测或评估；更稳定的置信度估计建议增采并独立验证。完整流程见[概率校准](calibration.md)。

## 8. 扩展模型库

新模型沿用相同题库，单独采集后与已有参考一起建库：

~~~bash
sleuth collect --suite private/suite.json --config private/model-c.json --name model-c --repeats 8 --output-dir artifacts/refs
sleuth train --suite private/suite.json --refs 'artifacts/refs/*.json' --output artifacts/bank-expanded.json
~~~

已有模型的参考直接复用。扩展后用新 bank 评估混淆情况，并重新生成校准文件。目标检测仍然每题请求一次，可直接对扩展后的候选集合评分。
