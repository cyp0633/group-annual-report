# 数据处理流水线使用指南

本文档说明如何从原始聊天数据生成前端可用的静态 JSON 文件。

## 概述

流水线分为以下几个步骤：

1. **话题聚类**（已有）：运行 `chat_topics_dashscope.py` 生成话题和片段数据
2. **消息打标**：将消息映射到 topic/segment
3. **统计计算**：计算用户统计、话题增强、社交图
4. **LLM 跑批**（可选）：生成用户奖项和话题分类/情绪
5. **前端数据生成**：汇总所有数据生成前端 JSON
6. **用户年度总结**：基于 LLM 生成个性化年度总结（集成在 run_pipeline 中）

## 一键运行并同步前端

新增辅助脚本 `analysis/run_pipeline.py`，用默认参数跑完消息打标与前端数据生成，并将产物直接复制到 `frontend/public/data`。

```bash
# 交互式运行（沿用默认路径，从 messages.json 开始）
uv run -m analysis.run_pipeline

# 非交互/CI 场景
uv run -m analysis.run_pipeline --yes

# 使用 ChatLab JSONL，并只统计 2026 年
uv run -m analysis.run_pipeline --input chat.jsonl --year 2026
```

要点：
- 若缺失 `analysis/out_topics/segments_with_topics.json` / `topic_stats.json`，会自动调用 `chat_topics_dashscope.py` 先生成（需要 `DASHSCOPE_API_KEY`）。
- 换了输入文件或 `--year` 后，必须加 `--force-topics --force-labels`（或换一组输出目录），否则会沿用上一次的话题结果。
- 想强制重跑话题聚类可加 `--force-topics`；支持通过 `--chat-extra-args ...` 透传高级参数到 `chat_topics_dashscope.py`。
- 如果存在 `analysis/out_frontend/enriched_messages.jsonl` 会复用，可加 `--force-enrich` 重新生成。
- 生成的前端文件仍保存在 `analysis/out_frontend/`，同时会复制到 `frontend/public/data/`。
- 可用 `--front-data-dir` 指定前端数据目录，其他参数（如关键词阈值）与 `build_frontend_data` 一致。

## 输入格式

所有接受聊天记录的命令都支持以下两种格式（自动识别），并支持用 `--year` 只取某一年：

- `messages.json`：`extract/extract.py` 的输出。
- ChatLab JSONL（`qq-chat-jsonl` 导出）：由 `analysis/pipeline/chatlab.py` 转成与 `messages.json` 相同的消息结构。

ChatLab JSONL 的转换规则：

- `content` 只包含发送者输入的文字和 `<图片>`、`<表情: 捂脸>` 这类占位符。图片文件名、图片描述（`altText`）和 OCR 文字不会写入，避免污染词云、关键词和向量。
- 语音转写沿用旧格式，写成 `<语音 21s: 转写文字>`。
- 系统提示、戳一戳等事件的 `sender_qq` 为 0，`content` 为空，原文保存在 `content_data.system`；它们不带 `seq`，因为导出文件中它们与相邻的真实消息共用同一个 `seq`。
- 撤回：导出文件同时保留了原消息和撤回记录时，只算一条消息。`withdrawn` 表示已撤回；只有存在对应的撤回提示时才有 `withdrawn_after`（秒）。
- 时间统一按北京时间处理。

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
uv run -m analysis.pipeline.enrich_messages \
  --input messages.json \
  --segments analysis/out_topics/segments_with_topics.json \
  --out analysis/out_frontend/enriched_messages.jsonl
```

**输出**: `analysis/out_frontend/enriched_messages.jsonl`

每条消息会增加 `topic_id`、`segment_id`、`is_noise` 字段。

## 步骤 2: 生成前端数据（基础版）

生成所有前端 JSON 文件（不含 LLM 奖项）：

```bash
uv run -m analysis.pipeline.build_frontend_data \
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
- `time_rhythm.json`: 时间分布（全群与个人的 7×24 热力图、群作息指标、作息奖项；凌晨 4 点换日）
- `user_persona.json`: 用户画像补充指标（Top话题、活跃时段、金句等）
- `topic_keywords.json`: 话题关键词/词频（仅大话题，需 jieba）
- `user_messaging_style.json`: 用户聊天风格（平均字数、表情密度、回复速度等）
- `social_centrality.json`: 社交网络中心性指标（度中心性、介数中心性、PageRank）
- `topic_loyalty.json`: 用户话题忠诚度（专注度评分、主导话题等）
- `achievements.json`: 成就统计（夜猫子、快速回复者、话题复燃者等）
- `user_activity_metrics.json`: 用户活跃度综合评分
- `media_stats.json`: 多媒体统计（语音/分享/文件）
- `wordcloud_monthly.json`: 全群每月词云（用于时间轴每月开头展示）
- `wordcloud_user_yearly.json`: 每人年度词云（用于个人报告展示）
- `user_annual_summaries.json`: 用户年度总结（LLM 生成，可选）

## 步骤 3: LLM 跑批（可选）

### 3.1 生成用户奖项（已弃用）

### 3.2 生成话题分类/情绪

```bash
uv run -m analysis.pipeline.llm_topic_labels \
  --topics analysis/out_topics/topic_stats.json \
  --out analysis/out_frontend/topics_labels_extra.json \
  --skip-noise  # 跳过噪声 topic (topic_id == -1)
  --resume  # 支持断点续跑
```

**输出**: `analysis/out_frontend/topics_labels_extra.json`

**注意**: 如果某些 topic 缺少 `title` 或 `summary`，脚本会跳过并给出警告。需要先运行 `chat_topics_dashscope.py` 生成话题标签（不要使用 `--no-labels`）。

### 3.3 生成用户年度总结

```bash
uv run -m analysis.pipeline.user_summaries \
  --out analysis/out_frontend \
  --api-key $DASHSCOPE_API_KEY \
  --model kimi-k2-thinking \
  --max-users 100 \
  --max-workers 4
```

**输出**: `analysis/out_frontend/user_annual_summaries.json`

**功能说明**:
- 为活跃用户（消息数 > 50）生成个性化年度总结
- 基于用户奖项、话题参与、活跃度等数据生成自然语言总结
- 自动控制长度（目标约 320 字，硬限制 360 字）
- 支持断点续跑和并发生成

**参数说明**:
- `--max-users`: 处理的最大用户数（默认 100，按消息数降序）
- `--max-workers`: 并发线程数（默认 4）
- `--dry-run`: 测试模式，打印完整 prompt 但不发送 API 请求
- `--model`: 模型名称（推荐 `kimi-k2-thinking` 或 `deepseek-reasoner`）
- 其他参数同 `llm_topic_labels`（`--rpm`, `--tpm`, `--use-responses` 等）

**测试/调试用法**:
```bash
# 先用 --dry-run 测试 prompt
uv run -m analysis.pipeline.user_summaries \
  --out analysis/out_frontend \
  --max-users 3 \
  --dry-run

# 确认 prompt 无误后正式运行
uv run -m analysis.pipeline.user_summaries \
  --out analysis/out_frontend \
  --api-key $DASHSCOPE_API_KEY \
  --max-users 100
```

### 3.4 重新生成前端数据（包含 LLM 结果）

在生成奖项和标签后，重新运行 `build_frontend_data` 以合并 LLM 结果：

```bash
uv run -m analysis.pipeline.build_frontend_data \
  --input messages.json \
  --enriched analysis/out_frontend/enriched_messages.jsonl \
  --segments analysis/out_topics/segments_with_topics.json \
  --topics analysis/out_topics/topic_stats.json \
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
uv run -m analysis.pipeline.enrich_messages \
  --input messages.json \
  --out analysis/out_frontend/enriched_messages.jsonl

# 3. 生成基础前端数据
uv run -m analysis.pipeline.build_frontend_data \
  --input messages.json \
  --out analysis/out_frontend

# 4. LLM 跑批（可选）
export DASHSCOPE_API_KEY="your-key"  # 或使用 OPENAI_API_KEY
uv run -m analysis.pipeline.llm_topic_labels \
  --out analysis/out_frontend/topics_labels_extra.json \
  --skip-noise \
  --resume

# 5. 生成用户年度总结（可选）
uv run -m analysis.pipeline.user_summaries \
  --out analysis/out_frontend \
  --api-key $DASHSCOPE_API_KEY \
  --max-users 100

# 6. 重新生成前端数据（包含 LLM 结果）
uv run -m analysis.pipeline.build_frontend_data \
  --input messages.json \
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
- `repeat_count`: 复读次数（15 分钟内发送与他人相同的文字；重复自己的话、纯图片、纯表情等不算）
- `longest_gap_break_hours`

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
每行一个 JSON 对象，已做脱敏，仅保留前端可能用到的最小字段：
`seq`, `sender_qq`, `timestamp`, `topic_id`, `segment_id`, `is_noise`, `msg_type`。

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
- `top_participants[]`: Top 8 参与者 `{user_id, message_count}`（不包含消息文本）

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

### user_messaging_style.json
用户聊天风格指标，每个用户包含：
- `user_id`: 用户ID
- `avg_message_length_words`: 平均消息字数
- `emoji_count`: 表情总数（QQ 表情 + Unicode emoji，逐个计数；不含图片表情包，也不含分享标题里的 emoji）
- `emoji_density`: 表情密度（表情数/消息数）
- `question_rate`: 提问比例（%）（基于 `?`/`？`，会忽略链接里的 `?`）
- `exclamation_rate`: 感叹比例（%）
- `reply_rate`: 回复/引用比例（%）（`reply_seq`/`quote_seq` 占比）
- `median_reply_latency_seconds`: 中位回复延迟（秒）
- `max_consecutive_messages`: 最大连续消息数
- `chronotype_hour`: 最活跃小时（浮点数）
- `chronotype_label`: 作息类型标签（Night Owl/Morning Person/Insomniac/Regular）

### social_centrality.json
社交网络中心性指标，每个用户包含：
- `user_id`: 用户ID
- `degree`: 度中心性（连接数）
- `betweenness_centrality`: 介数中心性（桥梁作用）
- `pagerank`: PageRank 值（影响力）

### topic_loyalty.json
用户话题忠诚度指标，每个用户包含：
- `user_id`: 用户ID
- `loyalty_score`: 忠诚度评分（0-1，值越高越专注于少数话题）
- `dominant_topic_id`: 主导话题ID
- `dominant_topic_ratio`: 主导话题占比

### achievements.json
全群成就统计：
```json
{
  "night_owls_count": 4,           // 夜猫子数量（3AM活跃）
  "sub_60s_responders_count": 5,   // 快速回复者数量（<60s）
  "reviver_count": 17,              // 话题复燃者数量
  "firestarter_5plus_count": 3,    // 话题发起者数量（≥5次）
  "monologuer_5plus_count": 26     // 连珠炮数量（连续≥5条消息）
}
```

### user_activity_metrics.json
用户活跃度综合评分，每个用户包含：
- `user_id`: 用户ID
- `nickname`: 昵称
- `activity_score`: 活跃度综合评分（0-100）
- `message_count`: 消息数
- `topic_participation_count`: 参与话题数
- `reply_engagement`: 回复互动数（发送+接收）
- `active_days`: 活跃天数
- `consistency_factor`: 一致性系数（0-1）
- `breakdown`: 评分细节
  - `message_score`: 消息量得分
  - `topic_score`: 话题参与得分
  - `engagement_score`: 互动得分
  - `days_score`: 活跃天数得分
  - `consistency_bonus`: 一致性加成（%）

### media_stats.json **[新增]**
多媒体消息统计，包含全局统计、排行榜和个人详细数据：

```json
{
  "global": {
    "voice_total": 40,                    // 语音消息总数
    "voice_duration_total": 889,          // 语音总时长（秒）
    "share_total": 135,                   // 分享链接总数
    "file_total": 4,                      // 文件传输总数
    "file_size_total": 382521071,         // 文件总大小（字节）
    "share_platforms": {                  // 分享平台分布
      "bilibili": 45,
      "chat_history": 30,
      "article": 20,
      "xiaohongshu": 15,
      "other": 25
    }
  },
  "rankings": {
    "voice_top3": [[1084281732, 15], ...],  // [user_id, count]
    "share_top3": [[359940551, 20], ...],
    "file_top3": [[1827457081, 2], ...]
  },
  "by_user": {
    "1084281732": {
      "voice": {
        "count": 15,
        "total_duration": 340,
        "max_duration": 50
      },
      "share": {
        "count": 12,
        "platform_counts": {"bilibili": 8, "article": 2, "other": 2},
        "night_count": 3
      },
      "image": {"count": 4},
      "file": {
        "count": 0,
        "total_size": 0
      },
      "awards": [                           // 媒体相关奖项
        "voice_king",                       // 🎙️ 语音话痨王 (≥5条)
        "voice_author",                     // 📖 语音长篇作家 (平均>30秒)
        "share_master",                     // 🔗 外链劳模 (≥5次)
        "bilibili_missionary",              // 📺 B站传教士 (B站≥5次)
        "xiaohongshu_ambassador",           // 📷 小红书安利官 (小红书≥5次)
        "chat_collector",                   // 💬 聊天记录收藏家 (≥3次)
        "night_sharer",                     // 🌃 夜间分享怪 (23:00-06:00 ≥3次)
        "academic_expert"                   // 📚 学术高人 (有PDF/文档)
      ]
    }
  }
}
```

**功能说明**:
- 统计 `msg_type` 为 `voice`/`share`/`file` 的消息
- 从 `content_data` 中提取语音时长、分享平台、文件大小等信息
- 自动识别分享平台：B站、小红书、聊天记录、文章等
- 计算全局统计和 TOP 3 排行榜（不关联具体用户内容，保护隐私）
- 为每个用户生成详细的媒体使用数据和奖项判定
- 前端首页显示全局统计，个人报告显示详细数据

**平台识别逻辑**:
- `bilibili`: app_msg 中包含 "bili"
- `chat_history`: app_msg 中包含 "multimsg"
- `article`: app_msg 中包含 "structmsg" 或 "news"
- `xiaohongshu`: 需扩展识别逻辑
- `other`: 未识别的平台

### user_annual_summaries.json **[新增，可选]**
用户年度总结（LLM 生成），每个用户包含：
- `summary_markdown`: 总结正文（自然语言，约 320 字）
- `one_liner`: 一句话评价
- `keywords`: 3-5 个关键词

**注意**: 此文件需要运行 `user_summaries.py` 单独生成，不包含在 `build_frontend_data` 的默认输出中。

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
