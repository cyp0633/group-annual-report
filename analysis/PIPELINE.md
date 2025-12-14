# 数据处理流水线使用指南

本文档说明如何从原始聊天数据生成前端可用的静态 JSON 文件。

## 概述

流水线分为以下几个步骤：

1. **话题聚类**（已有）：运行 `chat_topics_dashscope.py` 生成话题和片段数据
2. **消息打标**：将消息映射到 topic/segment
3. **统计计算**：计算用户统计、话题增强、社交图
4. **LLM 跑批**（可选）：生成用户奖项和话题分类/情绪
5. **前端数据生成**：汇总所有数据生成前端 JSON

## 一键运行并同步前端

新增辅助脚本 `analysis/run_pipeline.py`，用默认参数跑完消息打标与前端数据生成，并将产物直接复制到 `frontend/public/data`。

```bash
# 交互式运行（沿用默认路径，从 messages.json 开始）
python -m analysis.run_pipeline

# 非交互/CI 场景
python -m analysis.run_pipeline --yes
```

要点：
- 若缺失 `analysis/out_topics/segments_with_topics.json` / `topic_stats.json`，会自动调用 `chat_topics_dashscope.py` 先生成（需要 `DASHSCOPE_API_KEY`）。
- 想强制重跑话题聚类可加 `--force-topics`；支持通过 `--chat-extra-args ...` 透传高级参数到 `chat_topics_dashscope.py`。
- 如果存在 `analysis/out_frontend/enriched_messages.jsonl` 会复用，可加 `--force-enrich` 重新生成。
- 生成的前端文件仍保存在 `analysis/out_frontend/`，同时会复制到 `frontend/public/data/`。
- 可用 `--front-data-dir` 指定前端数据目录，其他参数（如关键词阈值）与 `build_frontend_data` 一致。

## 前置条件

### 1. 话题聚类（如果尚未完成）

```bash
python analysis/chat_topics_dashscope.py \
  --input messages.json \
  --out analysis/out_topics \
  --api-key $DASHSCOPE_API_KEY
```

这会生成：
- `analysis/out_topics/segments_with_topics.json`
- `analysis/out_topics/topic_stats.json`
- `analysis/out_topics/merged_topic_map.json`（可选）

### 2. 安装依赖

确保已安装必要的包：

```bash
# 必需：用于 LLM 调用
pip install openai

# 可选：用于关键词提取（如果使用 topic_keywords.json）
pip install jieba
```

## 步骤 1: 消息打标

将消息映射到 topic 和 segment：

```bash
python -m analysis.pipeline.enrich_messages \
  --input messages.json \
  --segments analysis/out_topics/segments_with_topics.json \
  --out analysis/out_frontend/enriched_messages.jsonl
```

**输出**: `analysis/out_frontend/enriched_messages.jsonl`

每条消息会增加 `topic_id`、`segment_id`、`is_noise` 字段。

## 步骤 2: 生成前端数据（基础版）

生成所有前端 JSON 文件（不含 LLM 奖项）：

```bash
python -m analysis.pipeline.build_frontend_data \
  --input messages.json \
  --enriched analysis/out_frontend/enriched_messages.jsonl \
  --segments analysis/out_topics/segments_with_topics.json \
  --topics analysis/out_topics/topic_stats.json \
  --out analysis/out_frontend \
  --revival-gap-hours 24.0 \
  --min-messages-for-keywords 100 \
  --keywords-topk 30
```

**输出文件**:
- `meta.json`: 群基本信息
- `timeline.json`: 按时间排序的话题列表
- `users.json`: 用户统计（不含奖项）
- `graph_data.json`: 社交网络图
- `search_index.json`: 搜索索引
- `global_stats.json`: 全群活跃统计（按日/按月、小时热力图等）
- `topic_metrics_extra.json`: 话题增强补充指标（跨度/复燃/Top参与者等）
- `user_persona.json`: 用户画像补充指标（Top话题、活跃时段、金句等）
- `topic_keywords.json`: 话题关键词/词频（仅大话题，需 jieba）

## 步骤 3: LLM 跑批（可选）

### 3.1 生成用户奖项

需要设置 API key（二选一）：

```bash
# 方式1: 使用 DashScope（推荐，自动使用兼容端点）
export DASHSCOPE_API_KEY="your-dashscope-key"

# 方式2: 使用其他 OpenAI-compatible API
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"  # 可选，默认 OpenAI
export OPENAI_MODEL="deepseek-v3.2"  # 可选，默认 deepseek-v3.2（与 chat_topics_dashscope.py 一致）
```

**注意**: 如果设置了 `DASHSCOPE_API_KEY`，会自动使用 DashScope 的兼容端点，无需单独配置 `OPENAI_BASE_URL`。

生成用户奖项：

```bash
python -m analysis.pipeline.llm_awards \
  --enriched analysis/out_frontend/enriched_messages.jsonl \
  --topics analysis/out_topics/topic_stats.json \
  --out analysis/out_frontend/users_awards.json \
  --resume  # 支持断点续跑
```

**输出**: `analysis/out_frontend/users_awards.json`

### 3.2 生成话题分类/情绪

```bash
python -m analysis.pipeline.llm_topic_labels \
  --topics analysis/out_topics/topic_stats.json \
  --out analysis/out_frontend/topics_labels_extra.json \
  --skip-noise  # 跳过噪声 topic (topic_id == -1)
  --resume  # 支持断点续跑
```

**输出**: `analysis/out_frontend/topics_labels_extra.json`

**注意**: 如果某些 topic 缺少 `title` 或 `summary`，脚本会跳过并给出警告。需要先运行 `chat_topics_dashscope.py` 生成话题标签（不要使用 `--no-labels`）。

### 3.3 重新生成前端数据（包含 LLM 结果）

在生成奖项和标签后，重新运行 `build_frontend_data` 以合并 LLM 结果：

```bash
python -m analysis.pipeline.build_frontend_data \
  --input messages.json \
  --enriched analysis/out_frontend/enriched_messages.jsonl \
  --segments analysis/out_topics/segments_with_topics.json \
  --topics analysis/out_topics/topic_stats.json \
  --awards analysis/out_frontend/users_awards.json \
  --topic-labels analysis/out_frontend/topics_labels_extra.json \
  --out analysis/out_frontend
```

## 完整流程示例

```bash
# 1. 话题聚类（如果未完成）
python analysis/chat_topics_dashscope.py \
  --input messages.json \
  --out analysis/out_topics \
  --api-key $DASHSCOPE_API_KEY

# 2. 消息打标
python -m analysis.pipeline.enrich_messages \
  --input messages.json \
  --out analysis/out_frontend/enriched_messages.jsonl

# 3. 生成基础前端数据
python -m analysis.pipeline.build_frontend_data \
  --input messages.json \
  --out analysis/out_frontend

# 4. LLM 跑批（可选）
export DASHSCOPE_API_KEY="your-key"  # 或使用 OPENAI_API_KEY
python -m analysis.pipeline.llm_awards \
  --out analysis/out_frontend/users_awards.json \
  --resume
python -m analysis.pipeline.llm_topic_labels \
  --out analysis/out_frontend/topics_labels_extra.json \
  --skip-noise \
  --resume

# 5. 重新生成前端数据（包含 LLM 结果）
python -m analysis.pipeline.build_frontend_data \
  --input messages.json \
  --awards analysis/out_frontend/users_awards.json \
  --topic-labels analysis/out_frontend/topics_labels_extra.json \
  --out analysis/out_frontend
```

## 输出文件说明

### meta.json
```json
{
  "group_id": 489984069,
  "total_messages": 123684,
  "start_timestamp": "2025-01-01 00:00:31",
  "end_timestamp": "2025-01-31 23:59:59",
  "total_topics": 53,
  "total_users": 50
}
```

### timeline.json
话题列表，每个话题包含：
- `topic_id`, `title`, `summary`
- `segments`, `messages`, `participants_count`
- `start_ts`, `end_ts`
- `top_speaker`, `intensity`, `hot_reply`, `top_segments`
- `category`, `sentiment_score`（如果运行了 LLM）

### users.json
用户字典，key 为 user_id（字符串），value 包含：
- `user_id`, `nickname`
- `message_count`, `topic_participation_count`
- `reply_received_count`, `reply_sent_count`
- `longest_gap_break_hours`
- `award`（如果运行了 LLM）

### graph_data.json
```json
{
  "nodes": [{"id": 123, "name": "nickname"}, ...],
  "edges": [{"source": 123, "target": 456, "weight": 5}, ...]
}
```

### search_index.json
```json
[
  {"topic_id": 22, "title": "...", "summary": "..."},
  ...
]
```

### enriched_messages.jsonl
每行一个 JSON 对象，包含原始消息字段 + `topic_id`, `segment_id`, `is_noise`。

### global_stats.json
全群活跃统计，包含：
- `date_series[]`: 每日统计 `{date, message_count, active_users, active_topics}`
- `month_series[]`: 每月统计 `{month, message_count, active_users, active_topics}`
- `hour_heatmap`: 7x24 矩阵（周几 x 小时）
- `total_by_hour[24]`: 每小时总消息量
- `top_active_hours[]`: Top 10 活跃时段 `{hour, message_count}`

### topic_metrics_extra.json
话题增强补充指标，每个话题包含：
- `topic_id`: 话题ID
- `duration_hours`: 话题持续时间（小时）
- `revival_count`: 话题复燃次数（相邻 segment 间隔 > 24h 的次数）
- `top_participants[]`: Top 8 参与者 `{user_id, message_count}`
- `highlight_quotes[]`: Top 5 被引用最多的消息
- `firestarter_user_id`: 话题发起者（第一条消息的发送者）

### user_persona.json
用户画像补充指标，每个用户包含：
- `user_id`: 用户ID
- `top_topics[]`: Top 5 话题 `{topic_id, message_count, rank}`
- `active_hours[24]`: 每小时消息量分布
- `firestarter_topics_count`: 作为话题发起者的次数
- `reviver_count`: 话题复燃次数（在断档后重新开启 segment）
- `top_quoted_messages[]`: Top 5 被引用最多的消息

### topic_keywords.json
话题关键词/词频，仅包含消息数 >= 100 的话题：
- `topic_id`: 话题ID
- `top_terms[]`: Top 30 关键词 `{term, weight}`（weight 为 TF 归一化值）

**注意**: 需要安装 `jieba` 包才能生成此文件。如果未安装，会跳过关键词提取。

## 常见问题

### Q: 消息打标时出现 "unmatched_messages"
A: 这是正常的，可能因为某些消息的 `seq` 不在任何 segment 范围内。这些消息会被标记为 `topic_id: null`。

### Q: LLM 跑批很慢/失败
A: 
- 使用 `--resume` 支持断点续跑
- 使用 `--max-users` 或 `--max-topics` 限制处理数量（测试用）
- 检查 API key 和 base_url 配置
- 如果遇到限流，可以通过命令行参数调整：
  - `--rate-limit-delay`: 请求间隔（秒，默认 0.1）
  - `--max-retries`: 最大重试次数（默认 3）
  - `--retry-delay`: 重试延迟基数（秒，默认 1.0，使用指数退避）

### Q: 如何支持 DashScope/DeepSeek 等其他 API？
A: 
- **DashScope**: 直接设置 `DASHSCOPE_API_KEY` 环境变量，会自动使用 DashScope 兼容端点
- **DeepSeek/其他**: 设置 `OPENAI_API_KEY` 和 `OPENAI_BASE_URL`：
  - DeepSeek: `OPENAI_BASE_URL=https://api.deepseek.com/v1`
  - 其他兼容端点同理

### Q: topic_id == -1 是什么？
A: 这是噪声 topic，表示聚类未归类的片段。在统计和可视化时默认过滤或单独展示。

## 性能优化

- 消息打标：O(n + m)，n 为消息数，m 为 segment 数
- 统计计算：O(n)，单次遍历消息
- LLM 跑批：受 API 速率限制，建议使用 `--resume` 支持中断续跑

