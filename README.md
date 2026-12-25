# 群聊年度总结

[![Python](https://img.shields.io/badge/Python-3.12+-blue.svg)](https://www.python.org/)
[![Bun](https://img.shields.io/badge/Bun-latest-black.svg)](https://bun.sh/)
[![React](https://img.shields.io/badge/React-19.2-blue.svg)](https://reactjs.org/)

这是一个用于分析群聊数据并生成精美年度总结报告的开源项目。它支持从某种特定聊天软件的数据库格式中提取消息，利用大语言模型（LLM）归纳全年的话题，并提供了一套现代化的前端可视化界面。

截图：[assets](./assets)

## 功能亮点

- **🔒 数据库消息提取**：支持从某种特定聊天软件的数据库格式中提取原始消息，并转换为结构化的 JSON 格式。
- **🤖 LLM 驱动的话题分析**：把聊天记录切成一段段对话并写好标题和摘要，再归成跨月的主线，按隐私程度决定哪些能展示。见 [analysis/topic_llm](./analysis/topic_llm/README.md)。
- **📊 多维度社交分析**：
    - **社交网络**：统计群友之间互动的次数，找出聊得最多和格外投缘的搭档。
    - **用户画像**：分析用户的聊天风格（表情包达人、文字长篇、快速回复者等）和活跃时段。
    - **媒体统计**：统计语音、分享链接、文件传输等数据，并自动识别平台（B站、小红书等）。
- **🏆 荣誉殿堂**：自动评选群友年度奖项，如“夜猫子”、“复读狂魔”、“外链劳模”等。
- **💻 精美前端展示**：基于 React + Vite + Tailwind 打造的响应式报告页面，支持话题时间轴、互动关系图谱、个人年度总结等功能。

## 快速开始

### 1. 环境准备

- **Python**: 3.12 或更高版本，使用 `uv`
- **Node.js/Bun**: 推荐使用 [Bun](https://bun.sh/) 以获得最佳性能
- **LLM API Key**: 只有话题部分需要，使用 OpenAI 兼容接口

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

词云会跳过 `analysis/pipeline/stopwords.txt` 里的词，可以按自己群的情况增减。

项目提供了一键式流水线脚本，可在本机算好全部统计并生成前端数据，不需要 API Key：

```bash
# 运行流水线（默认读取 messages.json）
python -m analysis.run_pipeline

# 使用 ChatLab JSONL，并只统计某一年
python -m analysis.run_pipeline --input chat.jsonl --year 2026
```

导出文件通常包含多年的记录，不加 `--year` 会统计全部年份。

该脚本会自动执行：
- 各项指标统计计算
- 前端数据生成：全体群友都能看的部分写进 `server/data/site`，每个人的报告写进 `server/data/reports`

### 4. 启动前端展示

```bash
cd frontend
bun install
bun run dev
```
打开浏览器访问 `http://localhost:5173` 即可查看你的群聊年度报告。

整个网站要登录才能看，数据由一个小后端提供，所以还需要在项目根目录另开一个终端：

```bash
python3 server/app.py --dev
```
本地预览不发邮件，输入 QQ 号就直接进去。

### 5. 部署

正式部署时，专属链接会发到每个人的 QQ 邮箱，点开就能进网站，看到群里的内容和自己的报告，看不到别人的报告。步骤见 [server/README.md](./server/README.md)。

## 项目结构

- `extract/`: 原始消息提取脚本。
- `analysis/pipeline/chatlab.py`: ChatLab JSONL 输入适配层。
- `analysis/`: 核心分析逻辑，包括话题归纳、指标计算和数据流水线。
- `frontend/`: 基于 React 的可视化报表源代码。
- `server/`: 网站的后端，只把数据交给登录的群友，把每个人的专属链接发到他的 QQ 邮箱。
- `analysis/pipeline/`: 具体的分析步骤实现。

## 进阶配置

出于开发者个人水平所限、群聊样本特征和成本考虑，内置参数并非最优。你可以根据需要调整分析参数，例如：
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