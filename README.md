# 群聊年度总结

[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![Bun](https://img.shields.io/badge/Bun-latest-black.svg)](https://bun.sh/)
[![React](https://img.shields.io/badge/React-19.2-blue.svg)](https://reactjs.org/)

这是一个用于分析群聊数据并生成精美年度总结报告的开源项目。它支持从某种特定聊天软件的数据库格式中提取消息，利用大语言模型（LLM）进行深度话题聚类和情感分析，并提供了一套现代化的前端可视化界面。

截图：[assets](./assets)

## 功能亮点

- **🔒 数据库消息提取**：支持从某种特定聊天软件的数据库格式中提取原始消息，并转换为结构化的 JSON 格式。
- **🤖 LLM 驱动的话题分析**：利用阿里云百炼\*、OpenAI 或 DeepSeek 等模型对接历史消息，自动进行话题切分、标题生成和内容摘要。
- **📊 多维度社交分析**：
    - **社交网络**：计算用户间的互动频率及社交中心性（PageRank、介数中心性）。
    - **用户画像**：分析用户的聊天风格（表情包达人、文字长篇、快速回复者等）和活跃时段。
    - **媒体统计**：统计语音、分享链接、文件传输等数据，并自动识别平台（B站、小红书等）。
- **🏆 荣誉殿堂**：自动评选群友年度奖项，如“夜猫子”、“复燃者”、“外链劳模”等。
- **💻 精美前端展示**：基于 React + Vite + Tailwind 打造的响应式报告页面，支持话题时间轴、互动关系图谱、个人年度总结等功能。

*：替换大模型 API 仅影响话题总结与个人年度总结。在 [chat_topics_dashscope.py](./analysis/chat_topics_dashscope.py) 中使用了阿里云百炼 text-embedding-v4 和 qwen3-rerank API，如需替换请自行修改代码。

## 快速开始

### 1. 环境准备

- **Python**: 3.12 或更高版本，使用 `uv`
- **Node.js/Bun**: 推荐使用 [Bun](https://bun.sh/) 以获得最佳性能
- **LLM API Key**: 推荐使用 DashScope (阿里云百炼) 或 OpenAI 兼容接口

### 2. 准备聊天记录

流水线支持两种输入，会自动识别：

- **ChatLab JSONL**（`qq-chat-jsonl` 导出）：无需转换，直接用 `--input` 指定文件。
- **messages.json**：用下面的脚本从数据库提取。

#### 从数据库提取 messages.json

解密该特定聊天软件数据库的方法请自行寻找。在已经解密的数据库中，编译 Protobuf 定义，运行提取脚本：

```bash
cd extract
protoc --python_out=. ./withdraw.proto ./message.proto
python extract.py # 需要根据脚本提示配置数据库路径
```

提取出的 `messages.json` 建议放置在项目根目录。

### 3. 运行分析流水线

在运行前请创建 `analysis/pipeline/stopwords.txt`，该文件用于词云创建过程中的停用词过滤。

项目提供了一键式流水线脚本，可完成从原始消息到前端数据的所有处理：

```bash
# 设置 API Key (以 DashScope 为例)
export DASHSCOPE_API_KEY="your_api_key_here"

# 运行流水线（默认读取 messages.json）
python -m analysis.run_pipeline

# 使用 ChatLab JSONL，并只统计某一年
python -m analysis.run_pipeline --input chat.jsonl --year 2026
```

导出文件通常包含多年的记录，不加 `--year` 会统计全部年份。

该脚本会自动执行：
- 话题聚类（Topic Clustering）
- 消息增强与打标
- 各项指标统计计算
- 前端静态 JSON 数据生成并同步至 `frontend/public/data`

### 4. 启动前端展示

```bash
cd frontend
bun install
bun run dev
```
打开浏览器访问 `http://localhost:5173` 即可查看你的群聊年度报告。

## 项目结构

- `extract/`: 原始消息提取脚本。
- `analysis/pipeline/chatlab.py`: ChatLab JSONL 输入适配层。
- `analysis/`: 核心分析逻辑，包括话题聚类、指标计算和数据流水线。
- `frontend/`: 基于 React 的可视化报表源代码。
- `analysis/pipeline/`: 具体的分析步骤实现。

## 进阶配置

出于开发者个人水平所限、群聊样本特征和成本考虑，内置参数并非最优。你可以根据需要调整分析参数，例如：
- 修改 `analysis/run_pipeline.py` 中的话题合并阈值。
- 在 `analysis/pipeline/build_frontend_data.py` 中自定义奖项判定逻辑。
- 在前端 `frontend/src/config/` 中调整可视化组件。

## 注意事项

许可证：GPLv3。

代码主要来自 vibe coding，使用者须自负责任。

本项目仅用于学习与内部娱乐目的，请尊重他人隐私，遵守相关法律法规。

## 致谢

<https://github.com/QQBackup/QQDecrypt> 项目及其参与者
<https://github.com/mobyw/GroupChatAnnualReport>
<https://linux.do/t/topic/416092>