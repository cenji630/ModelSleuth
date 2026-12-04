# API 配置

配置保存为 JSON。endpoint 填写完整请求地址，model 填写实际模型 ID：

~~~json
{
  "protocol": "openai-chat",
  "endpoint": "https://api.example.com/v1/chat/completions",
  "model": "YOUR_MODEL_ID",
  "api_key_env": "MODEL_API_KEY",
  "stream": true,
  "params": {"reasoning_effort": "medium"}
}
~~~

## 配置字段

| 字段 | 说明 |
| --- | --- |
| protocol | openai-chat、openai-responses、anthropic 或 gemini |
| endpoint | 完整 URL，包含资源路径，例如 /v1/chat/completions |
| model | 服务接受的模型 ID |
| api_key_env | 保存密钥的环境变量名，默认 MODEL_API_KEY |
| stream | 是否使用 SSE，默认 false |
| params | 附加请求参数，直接合并到正文 |
| headers | 自定义请求头，例如 HTTP-Referer、X-Title |

model、stream 使用顶层字段；messages、input、contents 由程序生成。params 用于填写模型支持的附加参数。

## 接口模板

| 接口 | 模板 | 认证 |
| --- | --- | --- |
| OpenAI Chat Completions / 兼容网关 | [openai-chat.json](../examples/openai-chat.json) | Bearer token |
| OpenAI Responses | [openai-responses.json](../examples/openai-responses.json) | Bearer token |
| OpenRouter | [openrouter.json](../examples/openrouter.json) | Bearer token |
| Anthropic Messages | [anthropic.json](../examples/anthropic.json) | x-api-key |
| Gemini GenerateContent | [gemini.json](../examples/gemini.json) | x-goog-api-key |

OpenRouter 使用 openai-chat 协议。provider、reasoning 等参数直接放在 params 中。为参考采集指定可信 provider，设置 allow_fallbacks:false，可避免服务商回退改变采样来源。

Gemini 的 URL 包含模型 ID，需与 model 保持一致。流式地址使用 :streamGenerateContent?alt=sse，非流式地址使用 :generateContent。

## 推理设置

模板统一使用 medium 推理。建库与检测应使用一致的推理和采样参数。

| 接口 | 配置路径 |
| --- | --- |
| OpenAI Chat Completions | params.reasoning_effort = "medium" |
| OpenAI Responses / OpenRouter | params.reasoning.effort = "medium" |
| Anthropic Messages | params.output_config.effort = "medium"；params.thinking.type = "adaptive" |
| Gemini | params.generationConfig.thinkingConfig.thinkingLevel = "MEDIUM" |

按模型支持的字段配置推理参数。Anthropic 模板使用 adaptive thinking 和 effort；调用原生 Messages 接口时，按服务要求补充 max_tokens。

temperature 等采样参数可在 params 中配置，其默认值由服务端决定。medium 的实际计算量因模型而异；不同推理设置可使用不同本地标签分别建库。

## 密钥

~~~bash
export MODEL_API_KEY='YOUR_API_KEY'
~~~

命令支持 --key-stdin，通过当前终端隐藏输入密钥。程序在运行时将密钥加入认证头；自定义 headers 会保存到请求元数据，适合填写应用名称等公开字段。

## 响应与重试

四种协议均支持 JSON 和 SSE。评分使用从最终可见文本中提取的答案；reported_model、usage 和耗时用于诊断。

网络故障、408、409、429 和 5xx 按 --retries 有界重试，采用带抖动的指数退避，并参考数字形式的 Retry-After。400、401、402、403、404 会停止启动新请求。格式错误可重试；通过完成状态和答案格式检查的回答进入参考库。

--timeout 控制 HTTP 各操作超时。整轮耗时还包括排队、限速和重试；持续收到 SSE 数据时，请求总时长可能超过该值。
