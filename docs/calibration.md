# 概率校准

校准用于调整分布的尖锐程度，使置信度更贴近验证数据中的实际表现。校准保留候选排序，检测时可选择原始分布或校准分布。

## 运行

~~~bash
sleuth calibrate --bank artifacts/bank.json --refs 'artifacts/refs/*.json' --output-dir artifacts/calibration
~~~

输入须为拟合该 bank 的完整参考文件。默认四折，每模型每题至少八条；同一模型各题参考数须一致，不同模型之间可以不同。

输出：

- calibration.json：温度参数、验证结果和对应 bank 摘要。
- report.json：原始及校准指标、留出划分和逐次预测。

## 温度变换

校准拟合全局正值 beta：

~~~text
p_cal(m) = p(m)^beta / ∑j p(j)^beta
~~~

beta 小于 1 时分布更平缓，大于 1 时更集中。原始分布保留在 raw_probabilities 中。

## 嵌套留出

为避免用同一份回答拟合并评估，校准分成内外两层：

1. 将各模型每题的参考按采样槽位分折，同槽位的各题回答组成一次多题检测。
2. 外层留出一折，使用其他折拟合指纹，对外层回答评分。
3. 在其余数据中再次留出内层折，使用内层留出预测拟合 beta。
4. 将 beta 应用到外层预测，评估校准效果。
5. 验证通过后，用全部外层原始预测拟合最终 beta，并绑定完整指纹库。

自动启用条件为：嵌套验证的 NLL 改善，且 Brier 不变差。未通过时保留报告，退出码为 2；检测命令会拒绝应用该校准文件。

report.json 保存训练与留出样本 ID、槽位、温度拟合记录和外层预测，可用于检查整个过程。校准在本地完成。

## 应用

~~~bash
sleuth detect --bank artifacts/bank.json --config private/target.json --calibration artifacts/calibration/calibration.json --output-dir artifacts/check-calibrated
sleuth evaluate --bank artifacts/bank.json --tests 'artifacts/tests/*.json' --calibration artifacts/calibration/calibration.json --output artifacts/calibrated-evaluation.json
~~~

增加模型、参考，或修改题目与拟合参数后，重新生成校准文件。

## 需要多少数据

八条参考是默认四折的运行下限。更稳定的置信度估计建议增采参考，并固定 bank 和校准参数后，用独立测试检查 NLL、Brier 及可靠性分箱。

留出拟合使用的参考少于完整库，多个折的训练数据也有重叠。当前校准使用参考内划分；跨服务商、推理设置等环境变化，应通过新测试单独验证。少量样本尤其难以估计罕见错误和极高置信度。
