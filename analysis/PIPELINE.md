# 数据处理流水线使用指南

本文档说明如何从原始聊天数据生成前端可用的静态 JSON 文件。

## 概述

流水线分为以下几个步骤：

1. **统计与前端数据**：计算用户统计、社交图、词云等，生成前端 JSON。全部在本机完成，不需要 API key
2. **话题主线与用户年度总结**：见 [topic_llm/README.md](topic_llm/README.md)，不在 run_pipeline 中
3. **发布**：把全体群友能看的数据和个人报告分开，见下面的步骤 3

## 一键运行并同步前端

`analysis/run_pipeline.py` 用默认参数生成前端数据，并在最后执行一次发布。

```bash
# 交互式运行（沿用默认路径，从 messages.json 开始）
uv run -m analysis.run_pipeline

# 非交互/CI 场景
uv run -m analysis.run_pipeline --yes

# 使用 ChatLab JSONL，并只统计 2026 年
uv run -m analysis.run_pipeline --input chat.jsonl --year 2026

# 已经用 topic_llm.split 拆好对话时，关系网会连同没点回复的接话一起统计
uv run -m analysis.run_pipeline --input chat.jsonl --year 2026 --conversations analysis/out_topic_llm_2026/instances.json
```

要点：
- 全部产物保存在 `analysis/out_frontend/`，里面有每个人的数据，不要部署。话题导出和年度总结也写进这里。
- 会从 QQ 下载每个人的头像存进 `users.json`，个人页的分享长图要用；不想下载就加 `--no-embed-avatars`，图里改用昵称的第一个字。
- 可用 `--front-data-dir` 和 `--reports-dir` 指定发布到哪里，其他参数与 `build_frontend_data` 一致。

## 输入格式

所有接受聊天记录的命令都支持以下两种格式（自动识别），并支持用 `--year` 只取某一年：

- `messages.json`：`extract/extract.py` 的输出。
- ChatLab JSONL（`qq-chat-jsonl` 导出）：由 `analysis/pipeline/chatlab.py` 转成与 `messages.json` 相同的消息结构。

ChatLab JSONL 的转换规则：

- `content` 只包含发送者输入的文字和 `<图片>`、`<表情: 捂脸>` 这类占位符。图片文件名、图片描述（`altText`）和 OCR 文字不会写入，避免污染词云。
- 语音转写沿用旧格式，写成 `<语音 21s: 转写文字>`。
- 系统提示、戳一戳等事件的 `sender_qq` 为 0，`content` 为空，原文保存在 `content_data.system`；它们不带 `seq`，因为导出文件中它们与相邻的真实消息共用同一个 `seq`。
- 撤回：导出文件同时保留了原消息和撤回记录时，只算一条消息。`withdrawn` 表示已撤回；只有存在对应的撤回提示时才有 `withdrawn_after`（秒）。
- 时间统一按北京时间处理。

## 步骤 1: 生成前端数据

依赖由 `uv` 自动安装。词云会跳过 `analysis/pipeline/stopwords.txt` 里的词（每行一个）；没有这个文件时只跳过少数几个最常见的词。带回复、表情或图片的消息，其中的文字也算进词云。

```bash
uv run -m analysis.pipeline.build_frontend_data \
  --input messages.json \
  --out analysis/out_frontend
```

**输出文件**:
- `meta.json`: 群基本信息
- `users.json`: 用户统计
- `graph_data.json`: 关系网：每两位群友互动的次数
- `global_stats.json`: 全群活跃统计（按日/按月、小时热力图等）
- `time_rhythm.json`: 时间分布（全群与个人的 7×24 热力图、群作息指标、作息奖项；凌晨 4 点换日）
- `user_persona.json`: 用户画像补充指标（活跃时段、被引用最多的消息）
- `user_messaging_style.json`: 用户聊天风格（平均字数、表情密度、回复速度等）
- `user_activity_metrics.json`: 每人的活跃天数
- `user_reactions.json`: 每人收到的表情回应
- `media_stats.json`: 多媒体统计（语音/分享/文件）
- `wordcloud_monthly.json`: 全群每月词云（用于时间轴每月开头展示）。`count` 是实际说了几次，`weight` 按词长加权，决定排序和字号
- `months.json` 和 `months/*.webp`: 时间线每月的名称和背景图，手写手放，可选；如 `{"2026-01": {"name": "红包月", "image": "2026-01.webp"}}`
- `wordcloud_user_yearly.json`: 每人年度词云（用于个人报告展示）
- `user_annual_summaries.json`: 用户年度总结（LLM 生成，可选）

## 步骤 2: 话题主线与用户年度总结

由 `analysis/topic_llm/verdict.py` 生成，要在归并主线之后运行，见 [topic_llm/README.md](topic_llm/README.md)。判词只给本人看，所以它读聊天原文，也读没公开的片段。

## 步骤 3: 发布

```bash
uv run -m analysis.publish_site
```

话题或年度总结更新之后都要再执行一次。它读 `analysis/out_frontend/`，写出：

- `server/data/site/`：有专属链接的群友都能看，包括时间线上的聊天原文。只有脚本里列出的文件会放进来，目录里其他的 JSON 会被删掉。`users.json` 只留昵称和头像，`media_stats.json` 和 `time_rhythm.json` 去掉每个人的明细。
- `server/data/reports/<QQ号>.json`：个人报告，只有本人的专属链接能打开，见 [server/README.md](../server/README.md)。“超过多少群友”这类比较需要全群的数字，每组数字各自排序，不带 QQ 号。

`frontend/public/` 里的东西会跟着网页一起部署，谁都能下载，所以不放任何数据。以前的版本放在 `frontend/public/data/` 里的文件，发布时会删掉。

下面说明的是 `analysis/out_frontend/` 里的文件。

## 输出文件说明

### meta.json
```json
{
  "group_id": 100200300,
  "total_messages": 123684,
  "start_timestamp": "2025-01-01 00:00:31",
  "end_timestamp": "2025-01-31 23:59:59",
  "total_users": 50
}
```

### users.json
用户字典，key 为 user_id（字符串），value 包含：
- `user_id`, `nickname`
- `message_count`
- `reply_received_count`, `reply_sent_count`
- `repeat_count`: 复读次数（15 分钟内发送与他人相同的文字；重复自己的话、纯图片、纯表情等不算）

### graph_data.json
```json
{
  "nodes": [{"id": 123, "name": "nickname", "sent": 40, "received": 35}, ...],
  "edges": [{"source": 123, "target": 456, "weight": 250, "forward": 130, "back": 120, "replies": 50, "affinity": 1.8}, ...]
}
```
每条消息最多算一次互动，不算回应自己：
- 用了回复/引用的，算回应被回复的人
- 没用的，算回应同一段对话里 10 分钟内的上一个发言人。对话来自 `--conversations`（`topic_llm.split` 写出的 `instances.json`）；不给这个参数时只统计回复/引用。真实数据里只有约 10% 的消息用了回复，而且各人习惯相差很大，所以最好给上

- `sent`, `received`: 回应别人的次数、被别人回应的次数
- 每两个人只有一条边。`forward` 是 source 回应 target 的次数，`back` 相反，`weight` 是两者之和，`replies` 是其中用了回复/引用的次数
- `affinity`: 投缘程度，实际互动次数是预期的几倍。预期次数按两个人各自的活跃程度推算，所以不会人人都指向最活跃的那几位。不到 50 次的为 `null`

### global_stats.json
全群活跃统计，包含：
- `month_series[]`: 每月统计 `{month, message_count, active_users}`
- `top_active_hours[]`: Top 10 活跃时段 `{hour, message_count}`
- `reaction_total`: 全群消息收到的表情回应总数
- `previous_year`: 首页六个数字在去年同期（与今年数据相同的月日范围）的值，另有 `start`、`end`；没用 `--year` 或没有去年的消息时为 `null`

### user_reactions.json
每人收到的表情回应（给消息贴的表情），没收到过的人不在里面。只有 ChatLab JSONL 有这项数据，而且只记了表情和数量，没记是谁贴的，所以算不出每人发出多少：
- `received`: 收到的总数
- `message_count`: 至少收到一个的消息数
- `top_messages[]`: 收到最多的 3 条 `{text, timestamp, count}`，只收到一个的不算

### user_persona.json
用户画像补充指标，每个用户包含：
- `user_id`: 用户ID
- `active_hours[24]`: 每小时消息量分布
- `top_quoted_messages[]`: Top 5 被引用最多的消息

### user_messaging_style.json
用户聊天风格指标，每个用户包含：
- `user_id`: 用户ID
- `avg_message_length_words`: 平均消息字数
- `emoji_count`: 表情总数（QQ 表情 + Unicode emoji，逐个计数；不含图片表情包，也不含分享标题里的 emoji）
- `emoji_density`: 表情密度（表情数/消息数）
- `question_rate`: 提问比例（%）（基于 `?`/`？`，会忽略链接里的 `?`）
- `reply_rate`: 回复/引用比例（%）（`reply_seq`/`quote_seq` 占比）
- `median_reply_latency_seconds`: 中位回复延迟（秒）
- `max_consecutive_messages`: 最大连续消息数
- `chronotype_label`: 作息类型标签（Night Owl/Morning Person/Insomniac/Regular）

### user_activity_metrics.json
用户活跃天数，每个用户包含：
- `user_id`: 用户ID
- `nickname`: 昵称
- `message_count`: 消息数
- `active_days`: 活跃天数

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
    "share_top3": [[10000001, 20], ...]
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
        "platform_counts": {"bilibili": 8, "article": 2, "other": 2}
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
扉页和判词（LLM 生成），每个用户包含：
- `style`: 体裁：原话集、词条、列传、判词诗、年终鉴定
- `cover_title`、`cover_intro`: 扉页上的一句原话和当时的情形；没有时页面用固定句式
- `scene`: 插画的画面，`analysis.topic_llm.illustrations` 照它画图
- 其余字段随体裁不同，见 `frontend/src/types/data.ts` 的 `Verdict`

文字里的群友写成 `{{QQ号}}`。

**注意**: 此文件需要运行 `analysis.topic_llm.verdict` 单独生成，不包含在 `build_frontend_data` 的默认输出中。
