# 数据格式

## 题库

题库是包含 probes 数组的 JSON。完整例题见 [suite.json](../examples/suite.json)。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| probes | 数组 | 至少一道题 |
| probes[].id | 字符串 | 唯一题目 ID |
| probes[].prompt | 字符串 | 发送给模型的完整提示词 |
| probes[].options | 字符串数组 | 按编号排列的选项，内容互异 |
| probes[].count | 整数 | 回答应包含的选项数量 |

编号从 1 开始，答案顺序参与评分。程序发送 prompt 原文，编写时应包含全部选项与编号，并与 options 顺序保持一致。修改提示词、选项或编号后，需重新采集对应指纹。

题库摘要在加载时自动计算。它用于检查续采和建库是否使用同一组题目。

## 答案提取

提取器接受固定数量、互异、范围内的整数编号，支持以下格式：

| 格式 | 示例 |
| --- | --- |
| 空白分隔 | 01 03 02 |
| 逗号分隔 | 1, 3, 2 |
| JSON 数组 | [1, 3, 2] |
| JSON 对象 | {"answer": [1, 3, 2]} |

也支持完整代码围栏、末尾单独一行或末尾 <answer> 标签中的答案。额外编号、重复编号、浮点数和越界值会被拒绝。原始可见文本保留到参考文件中，评分使用提取后的有序编号。

单独检查提取结果：

~~~bash
sleuth extract --suite private/suite.json --probe YOUR_PROBE_ID --text-file answer.txt
~~~

## 参考文件

每个模型保存为一个 JSON：

| 字段 | 说明 |
| --- | --- |
| model | 本地模型标签 |
| request | 采集使用的 API 配置 |
| suite_sha256 | 题库摘要 |
| dataset | 数据集标签，用于区分参考与独立测试 |
| target_per_question | 每题目标参考数 |
| samples | 已通过检查的回答 |

每条样本包含 probe_id、零起始 repeat、sample_id、raw_content、ranking、提取方式与诊断元数据。相同 repeat 的各题回答可组成一次完整测试。

sample_id 由题库、模型标签、请求配置、dataset、题目和采样槽位生成。独立测试使用新的 dataset 并重新采集回答。

MODEL.attempts.jsonl 记录每次尝试，包括 HTTP 失败和无效答案；建库只读取模型 JSON。有效回答逐条保存，--resume 仅补齐缺失槽位。若请求完成后进程在保存前异常退出，续采可能再次请求该槽位。

## 输出文件

| 文件 | 内容 |
| --- | --- |
| bank.json | 完整题库、候选模型、拟合参数与参考元数据 |
| run.json | 一次检测的配置、回答、进度与结果 |
| responses/MODEL.json | 检测采集的逐题回答 |
| evaluation.json | 组合与单题指标、混淆情况和逐次结果 |
| calibration.json | 校准参数及对应 bank 摘要 |
| report.json | 校准留出划分、预测与验证指标 |

bank 和校准文件包含内容摘要，用于检查完整性和配置匹配。校准与检测产物应随对应指纹库一起保存。bank 含完整题目；如果题库需要保密，请将这些文件存放在 private/ 或 artifacts/ 等本地目录。

## 检测结果

| 字段 | 说明 |
| --- | --- |
| best_candidate | 匹配程度最高的模型 |
| probabilities | 所有候选的最终分布，按概率降序 |
| question_probabilities | 每道题的候选分布 |
| extracted_answers | 提取出的有序编号和提取方式 |
| raw_probabilities | 启用校准时保留的原始组合分布 |
| confidence | 启用校准时的参数与来源 |

检测要求所有题目都有有效回答。缺失时返回错误和 missing 列表，完成续采后再评分。
