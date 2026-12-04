# ModelSleuth 文档

从可信接口采集回答，建立模型指纹，再用同一题库检测目标接口。

| 文档 | 内容 |
| --- | --- |
| [使用指南](workflow.md) | 从安装到采集、建库、检测与评估 |
| [API 配置](api.md) | 协议、认证、推理参数与流式响应 |
| [数据格式](data.md) | 题库字段、答案格式与输出文件 |
| [统计方法](method.md) | 排序分布拟合与多题汇总 |
| [概率校准](calibration.md) | 校准流程及结果解释 |
| [常见问题](troubleshooting.md) | 接口错误、重试与断点恢复 |
| [开发指南](development.md) | 模块结构、Python 接口与测试 |

## 命令速查

| 命令 | 用途 | API 请求 |
| --- | --- | --- |
| validate | 检查题库和接口配置 | 无 |
| extract | 从文本中提取选项编号 | 无 |
| collect | 采集一个模型的参考回答 | 有 |
| train | 拟合指纹库 | 无 |
| detect | 检测目标接口 | 有 |
| score | 对保存的回答重新评分 | 无 |
| evaluate | 评估独立测试集 | 无 |
| calibrate | 拟合并验证概率校准 | 无 |
| demo | 运行合成数据演示 | 无 |

运行 sleuth --help 或 sleuth COMMAND --help 查看参数。
