# 用 LLM 拆分全年对话

把一整年的群聊按 150–300 条一段切开，逐段交给 LLM 拆成"对话"，最后汇总成一个文件。这是话题流程的第一步，第二步会把相关的对话归并成全年话题（还没做）。

段的切法、发给模型的内容、提示词和请求参数，都和 [`analysis/topic_eval`](../topic_eval/README.md) 评测时完全一样，所以评测结果可以直接参考。2026 年的评测按人工标注打分，各模型的差距都在误差范围内，最后选了 qwen3.8-flash。

发给模型的每条消息都是全文，图片描述和图中文字完整保留，回复会标出它回复的是哪条（见评测的 README）。

## 用法

```bash
# 只切段、不发送：2026 年是 355 段，81,099 条消息
uv run -m analysis.topic_llm.split --input raw_test.jsonl --year 2026 --dry-run

# 先跑 2 段试通
uv run -m analysis.topic_llm.split --input raw_test.jsonl --year 2026 --model qwen3.8-flash --limit 2

# 跑全部
uv run -m analysis.topic_llm.split --input raw_test.jsonl --year 2026 --model qwen3.8-flash --workers 8
```

- 模型和 API key 沿用 `analysis/topic_eval/models.toml` 和 `keys.toml`。换接口地址时，改 `[providers.qianwen]` 的 `base_url`，key 写进 `keys.toml` 的 `qianwen`。也可以另建一个 provider，再把 qwen3.8-flash 的 `provider` 指过去。
- 每段的回答一到就保存，中断后重新运行会接着跑。
- 调用出错、输出被截断、输出格式不对的段，同一次运行里会再试一次，下次运行还会重试。
- 被内容审核拦截的段不会重试。加 `--fallback deepseek-flash`，会把这些段以及其他没做成的段交给第二个模型。
- 2026 年评测用过的 20 段，qwen3.8-flash 的回答已经复制到 `analysis/out_topic_llm/runs/` 下。只要模型 ID 和请求参数不变，就不会重新发送，即使换了接口地址也一样。

**这会把全年的聊天文字发给模型服务商。** 发送前的处理和评测相同：发言人换成代号，邮箱、长数字和链接会被遮盖，但正文里提到的真名、昵称不会处理。

## 费用和时间

按评测的结果估算（千问AI平台按量计费的价格，每段中位数 291 秒）：

- 全年约 ¥33，其中输出占大头，主要花在思考上。
- 4 个并发约 7 小时，8 个约 3.6 小时，16 个约 1.8 小时。并发能开多高取决于接口的限流。

## 输出

都在 `analysis/out_topic_llm/`，已加入 `.gitignore`。

| 文件 | 内容 |
|---|---|
| `chunks.json` | 切好的段，和发给模型的内容一致 |
| `speakers.json` | 代号对应的 QQ 号和昵称，只留在本地 |
| `runs/<模型>/<段>.json` | 模型的原始回答、token 用量和耗时 |
| `threads.json` | 全部对话，按开始时间排序 |

`threads.json` 里每个对话：

```json
{
  "id": "20260203-120001-1",
  "chunk": "20260203-120001",
  "model": "qwen3.8-flash",
  "title": "简历再帮我看一眼",
  "summary": "……",
  "start": "2026-02-03 20:10:05",
  "end": "2026-02-03 20:41:30",
  "speakers": {"U2": 4, "U5": 3, "U4": 1},
  "messages": [120001, 120002],
  "ids": [1, 2]
}
```

- `messages` 是消息的 seq。导出文件偶尔会重复使用同一个 seq（2026 年有 3 处），需要精确对应时，用 `chunk` 加 `ids`（段内编号，对应 `chunks.json`）。
- 没归进任何对话的消息不在这个文件里。评测中这类消息约占 1.5%。

## 局限

- 每段单独拆分。跨两段的对话会变成两个，要靠归并那一步接起来。
- 在评测中，人工判断为"同一件事"的消息对里，qwen3.8-flash 把 17% 拆到了不同对话，例如同一段留学生活、同一份实习的不同细节。这些也要靠归并合到一起。
