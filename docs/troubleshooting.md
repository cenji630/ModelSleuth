# 常见问题

## 接口与参数

| 问题 | 处理 |
| --- | --- |
| Missing API key | 设置 api_key_env 对应环境变量，或使用 --key-stdin |
| 401 / 403 | 检查密钥、模型权限和认证协议 |
| 400 / 404 | 检查完整 endpoint、model 和推理参数 |
| 402 | 检查账户额度 |
| 429 / 5xx / timeout | 降低 --workers、提高 --interval；失败后可 --resume |
| 无最终文本 | 检查是否只有推理、工具调用、空响应或拦截信息 |
| truncated / max_tokens | 检查服务端输出限制及模型所需参数 |
| invalid_answer | 检查尝试日志，核对选项编号与输出数量 |
| Resume differs | 恢复原配置，或为修改后的配置使用新目录 |
| 校准不匹配 | 使用对应 bank，或重新校准 |
| 校准未通过 | 查看 report.json，暂用原始分布 |

推理参数的配置方式见 [API 配置](api.md)。

## 如何恢复采集

原命令加 --resume。已有有效回答逐条保存，续采只处理缺失槽位。若 valid 小于 target，结果会列出 missing 并返回退出码 2。

Ctrl-C 后可能需要等待在途请求结束。异常退出留下锁文件时，先确认原进程已停止，再删除输出目录下对应的 .MODEL.lock；检测任务还可能留下 .detect.lock。

## 输出在哪里

stdout 为 JSON 结果，stderr 为进度和错误信息。采集目录中每模型一个 JSON，MODEL.attempts.jsonl 记录所有请求尝试。

| 退出码 | 含义 |
| --- | --- |
| 0 | 成功 |
| 2 | 配置或数据错误、采集不完整、校准未通过 |
| 130 | 键盘中断 |

## 为什么耗时超过 timeout

--timeout 控制 HTTP 各操作超时。命令总时长还包含排队、限速、重试及持续接收 SSE 数据的时间。
