#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generate a fictional group chat so the frontend can run without real data.

Writes messages.json and instances.json (which messages form a conversation) into --out. Everything is made up (users, text, ids).
Then build the frontend files with the real pipeline step:

    python -m analysis.utils.make_fake_data
    python -m analysis.pipeline.build_frontend_data \
        --input analysis/out_fake/messages.json --year 2026 \
        --conversations analysis/out_fake/instances.json \
        --out analysis/out_frontend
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

# title, active months, sentences
TOPICS = [
    ("论文 deadline 互相打气", [1, 2, 5, 6, 11],
     ["我这周还有两章没写", "审稿意见又来了", "导师说下周要看初稿", "参考文献格式怎么又报错", "通宵赶 ddl 的人举个手", "投稿系统又崩了", "实验数据终于跑出来了"]),
    ("求职与面试经验", [3, 4, 9, 10],
     ["今天面了一家，问了好多八股", "offer 终于下来了", "base 地点好纠结", "简历再帮我看一眼", "HR 说下周给结果", "笔试题有点离谱", "谢谢大家帮我改简历"]),
    ("读研还是工作", [2, 3, 12],
     ["读博真的值得吗", "我导人还不错", "工作两年再回来读也行", "实验室氛围很重要", "钱的问题得想清楚"]),
    ("周末聚餐安排", [1, 4, 7, 10, 12],
     ["这周末谁有空", "火锅还是烧烤", "我订位置吧", "新开的那家听说排队很久", "AA 还是轮流请", "我可能会迟到十分钟", "拍照的记得发群里"]),
    ("宿舍与搬家", [6, 7, 8, 9],
     ["房东又要涨租了", "搬家车五百块贵不贵", "新室友有点吵", "谁有多余的纸箱", "空调终于修好了", "楼下新开了便利店"]),
    ("健身打卡与减肥", [3, 4, 5, 8],
     ["今天跑了五公里", "打卡打卡", "不要再点奶茶了", "体重又涨了", "周末去爬山吧", "我报了游泳班"]),
    ("旅行计划与照片", [4, 5, 9, 10, 12],
     ["机票抢到了", "民宿订在古城里面", "天气预报说有雨", "我带了拍立得", "照片修好了发你们", "回程高铁几点", "这次一定要早起看日出"]),
    ("周五晚上开黑", [1, 2, 3, 6, 7, 8, 11, 12],
     ["今晚谁上线", "三缺一", "这把我真的没法玩", "你怎么又送了", "新赛季段位重置了", "语音开一下", "这个版本的角色强度离谱", "再来一把最后一把"]),
    ("追番与电影推荐", [1, 4, 7, 10],
     ["这部电影后劲好大", "不要剧透", "第二季比第一季强", "周末包场看吧", "片尾彩蛋看了吗", "原作党表示不满"]),
    ("桌游局", [2, 5, 9],
     ["这次我当狼", "新桌游规则太复杂了", "剧本杀本子谁来带", "你演技太好了", "下次再约吧"]),
    ("脱单大作战", [2, 5, 8, 11],
     ["他回我消息了", "这个相亲对象还行", "别催了别催了", "红包准备好了没", "感觉有戏", "距离太远还是算了"]),
    ("吵架与和好", [3, 6, 10],
     ["其实也不是什么大事", "我觉得你们都有道理", "冷静一下再说", "先别生气了", "抱抱"]),
    ("校园新闻与八卦", [1, 3, 5, 9, 11],
     ["听说食堂又涨价了", "图书馆开放时间变了", "那个老师要调走了", "新闻你们看了吗", "真的假的", "我也是刚听说"]),
    ("热搜围观", [2, 4, 6, 8, 10, 12],
     ["今天热搜看了吗", "营销号吧", "这个反转太快了", "不吃瓜了不吃瓜了", "评论区更精彩"]),
    ("数码产品剁手", [3, 6, 9, 11, 12],
     ["新耳机到了", "这个键盘手感好", "双十一凑单怎么算", "官方降价了", "你买早了哈哈", "二手平台有人出"]),
    ("美食探店", [1, 2, 4, 7, 8, 10],
     ["这家味道不错", "外卖又送错了", "我煮的面糊了", "奶茶新品试了没", "推荐一家咖啡店", "人均有点贵"]),
    ("天气与通勤吐槽", [1, 7, 8, 12],
     ["今天又下雨", "地铁挤到变形", "打车涨价了", "忘记带伞了", "降温了多穿点"]),
    ("音乐与演唱会", [5, 6, 10, 11],
     ["这首歌单曲循环了", "抢票失败了", "现场太炸了", "谁有多的票", "歌单更新了"]),
    ("工具与效率分享", [2, 4, 8, 11],
     ["这个插件太好用了", "我换了新的笔记软件", "脚本写好了开源吧", "快捷键记不住", "自动备份要开"]),
    ("毕业季与告别", [5, 6, 7],
     ["毕业快乐", "以后常联系", "散伙饭订哪里", "宿舍钥匙还回去了", "有点舍不得"]),
    ("宠物日常", [3, 5, 8, 9, 11],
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
    messages, conversations = [], []
    seq = 1000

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
                candidates = [i for i, t in enumerate(TOPICS) if month in t[1]] or list(range(len(TOPICS)))
                tid = rng.choice(candidates)
                _, _, sentences = TOPICS[tid]
                circle = rng.choice(CIRCLES)
                participants = rng.sample(circle, k=rng.randint(3, min(5, len(circle))))
                if rng.random() < 0.12:
                    participants = sorted(set(participants) | {rng.randrange(len(USERS))})
                weekend = day.weekday() >= 5
                hour = segment_hour(rng, participants, weekend)
                ts = day.replace(hour=hour, minute=rng.randint(0, 59), second=rng.randint(0, 59))
                length = int(rng.lognormvariate(3.0, 0.6))
                length = max(6, min(length, 90))
                recent, cur = [], ts
                conversations.append({"messages": recent})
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
                seq += rng.randint(1, 5)  # gaps between conversations

    # Reactions draw from their own generator, so that adding them left all messages as they were.
    react = random.Random(seed + 1)
    for m in messages:
        if m["msg_type"] != "system" and react.random() < (0.05 if m["timestamp"] >= str(YEAR) else 0.03):
            m["reaction_count"] = min(int(react.paretovariate(1.3)), len(USERS) - 1)

    return messages, conversations


def write_fake_summaries(data_dir: str):
    """Canned stand-ins for the LLM-written personal summaries (user_annual_summaries.json)."""
    data = Path(data_dir)
    users = json.loads((data / "users.json").read_text(encoding="utf-8"))
    rng = random.Random(1)
    covers = [("我六点就开始改了，现在还是第一版", "四月赶简历的那晚，群里问进度，隔了三个小时才回的这一句。"),
              ("它先看我的，我才看它的", "九月说起楼下那只猫，大家问怎么又迟到了。"),
              ("随便吃点，也就六个菜", "除夕前在群里晒晚饭，被问是不是请了客。")]
    verdicts = [
        {"style": "原话集", "quotes": [{"month": m, "context": c, "quote": q} for m, c, q in [
            (1, "晒新买的台灯", "它比我先下班"), (3, "快递送错楼", "邻居已经替我吃上了"), (4, "问几点睡", "这要看你说的是哪一天"),
            (6, "电风扇坏了", "它只是不想面对七月"), (8, "第一次做饭", "锅没事，主要是我有事"), (9, "群里约跑步", "我负责在终点等"),
            (11, "抢到半价耳机", "省下的钱已经花完了")]],
         "scene": "深夜的书桌前，一个人的背影趴在台灯下，手边是凉掉的外卖和亮着的手机。"},
        {"style": "词条", "definition": "一种在群内自然生长、以宵夜和截止日期为食的成员",
         "senses": [{"label": "夜行", "meaning": "指零点以后才开始回复上午的消息。", "example": "五月凌晨两点回了早上九点的“早”。"},
                    {"label": "囤积", "meaning": "指收藏了链接就算看过。", "example": "收藏夹在十月满过一次。"},
                    {"label": "导航", "meaning": "指带着大家走到对面的那个门。", "example": "国庆古城，绕城墙走了一整圈。"},
                    {"label": "试吃", "meaning": "指替全群先吃一口再决定要不要推荐。", "example": "“别点，但是你们也可以试试”。"}],
         "scene": "玻璃罩下摆着一碗泡面、一只闹钟和一叠便利贴，像展柜里的标本。"},
        {"style": "列传", "after": "仿一篇单传，按年月记事。", "title": "", "paragraphs": [
            "春，投简于诸司，凡五易其稿。{{10015839}}逐行为之批注，虽标点不贷①。面试之日，所问最难者乃急转弯，应声而对，座皆惊。",
            "夏五月，入职，未有席，先坐于廊，再徙会议室。六月，移席打印机侧，久之，能闻声而辨卡纸者为谁②。",
            "秋九月，答辩，图卷八易而后成。既转正，散红包于群，手气最薄者得一分钱，群为之哗③。"],
         "comment": "三徙其席而不拆其箱，搬家五分钟而毕，可谓知几矣。",
         "notes": [{"mark": "①", "text": "二月改简历，批注比正文还长。"}, {"mark": "②", "text": "新工位就在打印机旁边，听声音就知道是谁又卡纸了。"},
                   {"mark": "③", "text": "九月转正那天补发的红包。"}],
         "scene": "廊下摆着一张小案，一个人侧身坐着，身旁是没拆的箱子和一台吐着纸的机器。"},
        {"style": "判词诗", "title": "快递与猫",
         "lines": ["下楼本为取快递", "半路蹲下看小猫", "快递隔壁转三天", "照片倒是拍得高", "约好周五来开黑", "网线先被猫咬掉", "红包抢到一分钱", "截图发了三遍照"],
         "notes": [{"line": 3, "text": "三月的快递在隔壁城市转了三天才到。"}, {"line": 6, "text": "六月有个周五突然掉线，说是猫干的。"},
                   {"line": 7, "text": "除夕手气最差，按规矩还得发下一个。"}],
         "scene": "楼道口，一个人蹲着的背影伸手逗一只橘猫，身后是写着“快递”的纸箱。"},
        {"style": "年终鉴定", "summary": "该同志全年在群，出勤稳定，积极参与宵夜、开黑与看球等重点工作。",
         "achievements": ["二月牵头完成除夕红包接力，本人手气全群最差，未提出异议。", "六月连续三晚参与世界杯看球，第四天按时上班。", "十月带队游古城，绕城墙一周后找到正门。"],
         "problems": ["凌晨在线时间偏长，“马上睡”与实际入睡平均相差两小时。", "收藏链接较多，打开较少。"],
         "measures": ["说完“马上睡”后，由群友在一刻钟后点名核实。", "每收藏一条，须转述一条，转述不出的由猫代为审阅。"],
         "conclusion": "经研究，鉴定为合格，同意继续在群，明年仍负责带路。",
         "scene": "挂着“先进”锦旗的办公室里，一只手正往鉴定表上盖章，桌角放着搪瓷杯和猫。"},
    ]
    out = {}
    for n, uid in enumerate(users):
        title, intro = rng.choice(covers)
        out[uid] = {"cover_title": title, "cover_intro": intro, **verdicts[n % len(verdicts)]}
        if out[uid]["style"] == "列传":
            out[uid]["title"] = f"{{{{{uid}}}}}列传"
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
    messages, conversations = generate(args.seed)
    (out / "instances.json").write_text(json.dumps(conversations), encoding="utf-8")
    with open(out / "messages.json", "w", encoding="utf-8") as f:
        json.dump({"group_id": GROUP_ID, "messages": messages}, f, ensure_ascii=False, indent=1)
    print(f"[done] {len(messages)} messages -> {out}")


if __name__ == "__main__":
    main()
