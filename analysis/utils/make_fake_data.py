#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generate a fictional group chat so the frontend can run without real data.

Writes messages.json, segments_with_topics.json, topic_stats.json and
topics_labels_extra.json into --out. Everything is made up (users, text, ids).
Then build the frontend files with the real pipeline step:

    python -m analysis.utils.make_fake_data
    python -m analysis.pipeline.build_frontend_data \
        --input analysis/out_fake/messages.json --year 2026 \
        --enriched analysis/out_fake/enriched_messages.jsonl \
        --segments analysis/out_fake/segments_with_topics.json \
        --topics analysis/out_fake/topic_stats.json \
        --topic-labels analysis/out_fake/topics_labels_extra.json \
        --out frontend/public/data
"""

import argparse
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

YEAR = 2026
GROUP_ID = 100200300

# (nickname, chattiness, chronotype hour, reply speed, favourite media, weekend factor)
# weekend factor > 1: livelier at weekends; < 1: mostly on weekdays (often from work).
USERS = [
    ("阿霁", 10, 23, "fast", "text", 1.0),
    ("林小满", 9, 22, "fast", "image", 1.3),
    ("老陈", 8, 14, "slow", "share", 0.3),
    ("鹿鸣", 8, 1, "mid", "voice", 1.0),
    ("Kiwi", 7, 21, "fast", "text", 1.9),
    ("七月", 7, 3, "mid", "image", 1.2),
    ("周周", 6, 10, "slow", "file", 0.4),
    ("泡泡", 6, 20, "fast", "voice", 2.4),
    ("深海", 5, 2, "slow", "share", 0.9),
    ("小北", 5, 16, "mid", "text", 0.7),
    ("栗子", 4, 19, "mid", "image", 1.6),
    ("Mr.吴", 4, 7, "slow", "file", 0.5),
    ("苏打", 3, 0, "mid", "text", 1.1),
    ("云朵", 2, 8, "slow", "text", 0.6),
]
USER_IDS = [10000001 + i * 7919 for i in range(len(USERS))]

# category, title, summary, sentiment, active months, sentences
TOPICS = [
    ("学术工作", "论文 deadline 互相打气", "大家围绕 ddl 和审稿意见互相吐槽，也分享了一些写作和排版的小技巧。", 3, [1, 2, 5, 6, 11],
     ["我这周还有两章没写", "审稿意见又来了", "导师说下周要看初稿", "参考文献格式怎么又报错", "通宵赶 ddl 的人举个手", "投稿系统又崩了", "实验数据终于跑出来了"]),
    ("学术工作", "求职与面试经验", "秋招春招的面经、offer 对比和薪资讨论，夹杂着焦虑和互相安慰。", 5, [3, 4, 9, 10],
     ["今天面了一家，问了好多八股", "offer 终于下来了", "base 地点好纠结", "简历再帮我看一眼", "HR 说下周给结果", "笔试题有点离谱", "谢谢大家帮我改简历"]),
    ("学术工作", "读研还是工作", "围绕读博、保研和工作的选择展开的长期讨论。", 4, [2, 3, 12],
     ["读博真的值得吗", "我导人还不错", "工作两年再回来读也行", "实验室氛围很重要", "钱的问题得想清楚"]),
    ("生活日常", "周末聚餐安排", "约饭地点、时间的反复拉扯，最后总是回到火锅。", 8, [1, 4, 7, 10, 12],
     ["这周末谁有空", "火锅还是烧烤", "我订位置吧", "新开的那家听说排队很久", "AA 还是轮流请", "我可能会迟到十分钟", "拍照的记得发群里"]),
    ("生活日常", "宿舍与搬家", "租房、合租和搬家的琐事吐槽，互相介绍靠谱的搬家师傅。", 5, [6, 7, 8, 9],
     ["房东又要涨租了", "搬家车五百块贵不贵", "新室友有点吵", "谁有多余的纸箱", "空调终于修好了", "楼下新开了便利店"]),
    ("生活日常", "健身打卡与减肥", "晨跑、撸铁和饮食管理的互相监督，偶尔有人偷懒被点名。", 7, [3, 4, 5, 8],
     ["今天跑了五公里", "打卡打卡", "不要再点奶茶了", "体重又涨了", "周末去爬山吧", "我报了游泳班"]),
    ("生活日常", "旅行计划与照片", "年中和年底的两次出行计划，攻略、车票和随手拍的照片。", 9, [4, 5, 9, 10, 12],
     ["机票抢到了", "民宿订在古城里面", "天气预报说有雨", "我带了拍立得", "照片修好了发你们", "回程高铁几点", "这次一定要早起看日出"]),
    ("游戏娱乐", "周五晚上开黑", "各种联机游戏的组队、翻车和复盘，嘲讽与互吹并存。", 8, [1, 2, 3, 6, 7, 8, 11, 12],
     ["今晚谁上线", "三缺一", "这把我真的没法玩", "你怎么又送了", "新赛季段位重置了", "语音开一下", "这个版本的角色强度离谱", "再来一把最后一把"]),
    ("游戏娱乐", "追番与电影推荐", "新番吐槽、电影院观影后的剧透争论，还有年度榜单安利。", 7, [1, 4, 7, 10],
     ["这部电影后劲好大", "不要剧透", "第二季比第一季强", "周末包场看吧", "片尾彩蛋看了吗", "原作党表示不满"]),
    ("游戏娱乐", "桌游局", "狼人杀、剧本杀与新入手的桌游，下一次约局的时间总是定不下来。", 9, [2, 5, 9],
     ["这次我当狼", "新桌游规则太复杂了", "剧本杀本子谁来带", "你演技太好了", "下次再约吧"]),
    ("情感关系", "脱单大作战", "互相介绍对象、分享相亲故事，和一些善意的起哄。", 6, [2, 5, 8, 11],
     ["他回我消息了", "这个相亲对象还行", "别催了别催了", "红包准备好了没", "感觉有戏", "距离太远还是算了"]),
    ("情感关系", "吵架与和好", "朋友之间的小摩擦和调解，大家各自站队又互相劝和。", 4, [3, 6, 10],
     ["其实也不是什么大事", "我觉得你们都有道理", "冷静一下再说", "先别生气了", "抱抱"]),
    ("时事八卦", "校园新闻与八卦", "学校政策、食堂涨价、教授轶事等不负责任的八卦。", 6, [1, 3, 5, 9, 11],
     ["听说食堂又涨价了", "图书馆开放时间变了", "那个老师要调走了", "新闻你们看了吗", "真的假的", "我也是刚听说"]),
    ("时事八卦", "热搜围观", "围观各种热搜事件，看法不一，偶尔吵起来后立刻转移话题。", 5, [2, 4, 6, 8, 10, 12],
     ["今天热搜看了吗", "营销号吧", "这个反转太快了", "不吃瓜了不吃瓜了", "评论区更精彩"]),
    ("消费购物", "数码产品剁手", "新手机、耳机、键盘的比价和开箱，夹杂着双十一战报。", 8, [3, 6, 9, 11, 12],
     ["新耳机到了", "这个键盘手感好", "双十一凑单怎么算", "官方降价了", "你买早了哈哈", "二手平台有人出"]),
    ("消费购物", "美食探店", "新开的小馆子、外卖踩雷和自己下厨的失败作品。", 9, [1, 2, 4, 7, 8, 10],
     ["这家味道不错", "外卖又送错了", "我煮的面糊了", "奶茶新品试了没", "推荐一家咖啡店", "人均有点贵"]),
    ("生活日常", "天气与通勤吐槽", "极端天气、地铁拥挤和打车价格的日常抱怨。", 3, [1, 7, 8, 12],
     ["今天又下雨", "地铁挤到变形", "打车涨价了", "忘记带伞了", "降温了多穿点"]),
    ("游戏娱乐", "音乐与演唱会", "歌单分享、抢票大战和演唱会现场视频。", 9, [5, 6, 10, 11],
     ["这首歌单曲循环了", "抢票失败了", "现场太炸了", "谁有多的票", "歌单更新了"]),
    ("学术工作", "工具与效率分享", "编辑器、笔记软件、自动化脚本和各种效率工具的互相安利。", 7, [2, 4, 8, 11],
     ["这个插件太好用了", "我换了新的笔记软件", "脚本写好了开源吧", "快捷键记不住", "自动备份要开"]),
    ("情感关系", "毕业季与告别", "年中毕业、散伙饭和各奔东西的感慨。", 4, [5, 6, 7],
     ["毕业快乐", "以后常联系", "散伙饭订哪里", "宿舍钥匙还回去了", "有点舍不得"]),
    ("生活日常", "宠物日常", "猫猫狗狗的照片接龙，以及各种养宠烦恼。", 10, [3, 5, 8, 9, 11],
     ["我家猫又拆家了", "发照片发照片", "它今天吃了两碗", "带去打疫苗了", "好想摸"]),
]

SHARE_SOURCES = [
    ("bilibili", "https://www.bilibili.com/video/BV1xx411c7mD", "【年度混剪】这一年我们看过的番"),
    ("bilibili", "https://b23.tv/AbCdEf", "UP 主的新视频，建议三连"),
    ("xiaohongshu", "https://www.xiaohongshu.com/discovery/item/64a1", "超好吃的探店笔记"),
    ("xiaohongshu", "https://xhslink.com/a/xyz", "周末去哪玩 | 攻略合集"),
    ("weibo", "https://weibo.com/123/Abc", "今日热搜话题讨论"),
    ("zhihu", "https://www.zhihu.com/question/1", "如何评价这件事？"),
    ("douyin", "https://www.douyin.com/video/1", "笑死我了这个"),
    ("wechat_mp", "https://mp.weixin.qq.com/s/xxx", "一篇值得读的长文"),
    ("youtube", "https://youtu.be/dQw4w9WgXcQ", "Never gonna give you up"),
    ("other", "https://example.com/post/1", "一个有意思的链接"),
]
FILES = ["论文终稿.pdf", "简历v3.docx", "资料合集.zip", "旅行攻略.pdf", "照片原图.zip", "会议记录.txt", "表格.xlsx"]
VOICE_TEXTS = ["哈哈哈哈你等一下我马上过来", "我刚到楼下你们在哪", "这个事情我觉得不太对劲", "晚上吃什么都行你们定", "我现在在地铁上信号不太好", "好的收到明天见"]
# Friend circles: most conversations stay inside one, so the social graph is not a clique.
CIRCLES = [[0, 1, 2, 4, 9], [1, 3, 5, 8, 12], [2, 6, 7, 10, 11], [0, 3, 7, 13], [4, 5, 9, 12]]
EMOJI = ["😂", "😅", "🥹", "😭", "👍", "🤔", "🎉", "🙏", "[表情:捂脸]", "[表情:微笑]"]


def fmt(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def pick_user(rng, topic_users, hour, weekend):
    """Weighted by chattiness, nudged toward users whose chronotype is near `hour`
    and who like to chat on this kind of day."""
    weights = []
    for idx in topic_users:
        _, chatty, chrono, _, _, wf = USERS[idx]
        diff = min(abs(hour - chrono), 24 - abs(hour - chrono))
        w = chatty * (2.2 if diff <= 2 else 1.2 if diff <= 5 else 0.6 if diff <= 8 else 0.2)
        weights.append(w * (wf if weekend else 1 / wf) ** 0.5)
    return rng.choices(topic_users, weights=weights, k=1)[0]


def segment_hour(rng, participants, weekend):
    """Mostly the group's usual evening peak; sometimes the schedule of whoever starts it."""
    roll = rng.random()
    if roll < 0.4:
        chrono = USERS[rng.choice(participants)][2]
        return int(round(chrono + rng.gauss(0, 1.3))) % 24
    if not weekend and roll < 0.6:
        return rng.choice([10, 11, 14, 15, 16])  # office-hours chatter
    weights = [4, 3, 2.5, 1.5, .8, .3, .5, 1, 2, 3, 3, 4, 4, 3, 3, 3, 3, 4, 5, 7, 8, 9, 8, 5]
    if weekend:  # sleeping in: later mornings, longer nights
        weights = [w * (1.5 if h < 4 or h >= 13 else 0.6 if h < 11 else 1.0) for h, w in enumerate(weights)]
    return rng.choices(range(24), weights=weights)[0]


def make_message(rng, seq, uid_idx, ts, text, recent, topic_sentences):
    name = USERS[uid_idx][0]
    media = USERS[uid_idx][4]
    msg = {
        "seq": seq,
        "sender_qq": USER_IDS[uid_idx],
        "sender_nickname": name,
        "timestamp": fmt(ts),
        "content": text,
        "msg_type": "text",
    }
    roll = rng.random()
    boost = 2.5
    p_voice = 0.05 * (boost if media == "voice" else 1)
    p_image = 0.07 * (boost if media == "image" else 1)
    p_share = 0.04 * (boost if media == "share" else 1)
    p_file = 0.012 * (boost * 2 if media == "file" else 1)
    if roll < p_voice:
        dur = rng.randint(2, 58)
        t = rng.choice(VOICE_TEXTS) if rng.random() < 0.8 else ""
        msg.update(msg_type="voice", content="<语音>", content_data={"voice": {"duration": dur, "text": t}})
    elif roll < p_voice + p_image:
        msg.update(msg_type="image", content="<图片>")
    elif roll < p_voice + p_image + p_share:
        src, url, title = rng.choice(SHARE_SOURCES)
        payload = {"url": url, "title": title}
        if src not in ("other", "wechat_mp"):
            payload["source"] = src
        msg.update(
            msg_type="share",
            content=f"<分享: {title}>",
            content_data={"share": {"title": title, "app_msg": json.dumps(payload, ensure_ascii=False)}},
        )
    elif roll < p_voice + p_image + p_share + p_file:
        name_f = rng.choice(FILES)
        msg.update(msg_type="file", content=f"<文件: {name_f}>", content_data={"file": {"name": name_f, "size": rng.randint(20_000, 40_000_000)}})
    else:
        if rng.random() < 0.18:
            text += rng.choice(EMOJI)
        if rng.random() < 0.12:
            text += "？"
        elif rng.random() < 0.08:
            text += "！"
        msg["content"] = text

    # Replies / quotes, and the occasional withdrawn message.
    if recent and rng.random() < 0.22:
        target = rng.choice(recent[-12:])
        msg["reply_seq" if rng.random() < 0.6 else "quote_seq"] = target
    if rng.random() < 0.012:
        msg["withdrawn"] = True
        msg["withdrawn_after"] = round(rng.uniform(1.5, 110), 1)
    return msg


def generate(seed: int):
    rng = random.Random(seed)
    messages, segments = [], []
    seq = 1000
    seg_sets = {}

    def day_plan(year, scale):
        d = datetime(year, 1, 1)
        end = datetime(year, 12, 20) if year == YEAR else datetime(year, 12, 31)
        while d <= end:
            yield d, scale
            d += timedelta(days=1)

    for year, scale in ((YEAR - 1, 0.35), (YEAR, 1.0)):
        for day, sc in day_plan(year, scale):
            month = day.month
            # weekends and some months are livelier
            base = 1.9 if day.weekday() >= 5 else 1.5
            n_segments = max(0, int(rng.gauss(base * sc, 1.0)))
            if rng.random() < 0.06:
                n_segments = 0  # quiet days
            for _ in range(n_segments):
                candidates = [i for i, t in enumerate(TOPICS) if month in t[4]] or list(range(len(TOPICS)))
                tid = rng.choice(candidates)
                _, title, _, _, _, sentences = TOPICS[tid]
                circle = rng.choice(CIRCLES)
                participants = rng.sample(circle, k=rng.randint(3, min(5, len(circle))))
                if rng.random() < 0.12:
                    participants = sorted(set(participants) | {rng.randrange(len(USERS))})
                weekend = day.weekday() >= 5
                hour = segment_hour(rng, participants, weekend)
                ts = day.replace(hour=hour, minute=rng.randint(0, 59), second=rng.randint(0, 59))
                length = int(rng.lognormvariate(3.0, 0.6))
                length = max(6, min(length, 90))
                seq_start = seq + 1
                recent, cur = [], ts
                for _i in range(length):
                    seq += 1
                    uidx = pick_user(rng, participants, cur.hour, weekend)
                    speed = USERS[uidx][3]
                    gap = {"fast": 15, "mid": 45, "slow": 120}[speed]
                    cur += timedelta(seconds=max(2, int(rng.expovariate(1 / gap))))
                    text = rng.choice(sentences)
                    m = make_message(rng, seq, uidx, cur, text, recent, sentences)
                    messages.append(m)
                    recent.append(seq)
                    if rng.random() < 0.004 and year == YEAR:
                        seq += 1
                        messages.append(
                            {
                                "seq": seq,
                                "sender_qq": USER_IDS[0],
                                "sender_nickname": USERS[0][0],
                                "timestamp": fmt(cur + timedelta(seconds=1)),
                                "content": "",
                                "msg_type": "system",
                                "content_data": {"system": {"type": "featured_message", "target_qq": USER_IDS[uidx]}},
                            }
                        )
                if year == YEAR:
                    last = fmt(cur)
                    seg_msgs = [mm for mm in messages if seq_start <= mm["seq"] <= seq]
                    parts = sorted({mm["sender_qq"] for mm in seg_msgs if mm["msg_type"] != "system"})
                    segments.append(
                        {
                            "group_id": GROUP_ID,
                            "topic_id": tid,
                            "start_ts": fmt(ts),
                            "end_ts": last,
                            "utterance_count": len(seg_msgs),
                            "message_count": len(seg_msgs),
                            "participants_count": len(parts),
                            "participants": parts,
                            "text_preview": " / ".join(mm["content"] for mm in seg_msgs[:4])[:200],
                            "utter_seq_min": seq_start,
                            "utter_seq_max": seq,
                        }
                    )
                seq += rng.randint(1, 5)  # gaps between segments

    return messages, segments


def build_topic_stats(segments):
    stats = {}
    for s in segments:
        st = stats.setdefault(
            s["topic_id"],
            {"topic_id": s["topic_id"], "segments": 0, "messages": 0, "participants": set(), "start_ts": s["start_ts"], "end_ts": s["end_ts"]},
        )
        st["segments"] += 1
        st["messages"] += s["message_count"]
        st["participants"].update(s["participants"])
        st["start_ts"] = min(st["start_ts"], s["start_ts"])
        st["end_ts"] = max(st["end_ts"], s["end_ts"])
    out = []
    for tid, st in stats.items():
        _, title, summary, *_ = TOPICS[tid]
        out.append(
            {
                "topic_id": tid,
                "segments": st["segments"],
                "messages": st["messages"],
                "participants_count": len(st["participants"]),
                "start_ts": st["start_ts"],
                "end_ts": st["end_ts"],
                "title": title,
                "summary": summary,
            }
        )
    out.sort(key=lambda x: -x["messages"])
    return out


def write_fake_summaries(data_dir: str):
    """Canned stand-ins for the LLM-written personal summaries (user_annual_summaries.json)."""
    data = Path(data_dir)
    users = json.loads((data / "users.json").read_text(encoding="utf-8"))
    rng = random.Random(1)
    liners = ["一个半夜还在线、什么话题都能接上的群友。", "群里的气氛担当，三句话里有两句在玩梗。", "话不多，但每次开口都很到点。", "靠谱的情报员，链接和文件都是你发的。", "表情包比文字更有说服力的人。"]
    out = {}
    for uid, u in users.items():
        name = u.get("nickname") or uid
        out[uid] = {
            "summary_markdown": (
                f"{name}，今年你在群里发了 {u.get('message_count', 0)} 条消息，参与了 {u.get('topic_participation_count', 0)} 个话题。\n"
                "无论是凌晨的闲聊还是饭点的约局，你总能接上大家的话头。这份总结是假数据生成的，仅用于预览前端效果。"
            ),
            "one_liner": rng.choice(liners),
            "keywords": rng.sample(["开黑", "约饭", "赶 ddl", "深夜在线", "吃瓜", "安利", "打卡", "复读"], k=4),
        }
    (data / "user_annual_summaries.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[done] {len(out)} fake summaries -> {data}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="analysis/out_fake")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--summaries", metavar="DATA_DIR", help="only write fake user_annual_summaries.json next to the built users.json")
    args = ap.parse_args()
    if args.summaries:
        write_fake_summaries(args.summaries)
        return

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    messages, segments = generate(args.seed)
    topic_stats = build_topic_stats(segments)
    labels = [
        {"topic_id": tid, "category": TOPICS[tid][0], "sentiment_score": TOPICS[tid][3]}
        for tid in sorted({s["topic_id"] for s in segments})
    ]

    def dump(name, data):
        with open(out / name, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)

    dump("messages.json", {"group_id": GROUP_ID, "messages": messages})
    dump("segments_with_topics.json", segments)
    dump("topic_stats.json", topic_stats)
    dump("topics_labels_extra.json", labels)
    print(f"[done] {len(messages)} messages, {len(segments)} segments, {len(topic_stats)} topics -> {out}")


if __name__ == "__main__":
    main()
