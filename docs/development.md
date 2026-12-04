# 开发指南

## 安装与检查

~~~bash
python -m pip install -e '.[dev]'
ruff check .
ruff format --check .
pytest -q
sleuth demo --suite examples/suite.json --output-dir artifacts/dev-demo
python -m build
~~~

测试通过合成回答与 httpx.MockTransport 在本地运行。覆盖协议解析、SSE、异常重试、断点续采、答案提取、数据隔离和嵌套校准。CI 在 Python 3.10 与 3.13 上运行。

## 模块结构

| 模块 | 职责 |
| --- | --- |
| config | 题库和 API 配置加载、字段检查 |
| api | 请求构造、认证、JSON/SSE 响应解析 |
| extraction | 提取有序选项编号 |
| collection | 并发、限速、重试、保存与恢复 |
| model | 排序分布拟合、指纹库和预测 |
| evaluation | 单题及组合评估 |
| calibration | 嵌套留出与温度校准 |
| detection | 组织目标请求和保存检测结果 |
| storage | JSON 读写、内容摘要和文件锁 |
| cli / demo | 命令行与离线演示 |

## Python 接口

~~~python
from model_fingerprint.collection import load_references
from model_fingerprint.config import load_suite
from model_fingerprint.model import Bank
from model_fingerprint.storage import read_json

suite = load_suite("private/suite.json")
rows = load_references(
    ["artifacts/refs/model-a.json", "artifacts/refs/model-b.json"],
    suite,
)
bank = Bank.fit(rows, suite, strength=16)
bank.save("artifacts/bank.json")

# answers.json: 题目 ID → 原始回答字符串
answers = read_json("private/answers.json")
result = bank.predict(answers)
print(result["probabilities"])
~~~

可单独调用 extract_answer(text, probe) 提取答案。collect 和 detect 接收 ApiClient；调用结束后关闭客户端。

## 扩展接口

新增 API 适配时，在 config 中注册协议，在 api 中实现请求构造和最终文本解析。添加正常响应、流式完成、截断和 HTTP 错误的 mock 测试，保持采集与统计模块之间的接口稳定。

评分或校准方法变更时，同步更新算法标记及文档，并说明已有指纹是否需要重建。

## 打包

构建生成 wheel 与源码包。wheel 包含 Python 模块及 sleuth 命令；源码包还包含示例、文档和测试。示例从克隆仓库或源码包使用，也可以直接传入自己的文件路径。
