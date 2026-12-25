#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Write made-up topics.json, home.json and replays.json, to go with the rest of the fake data.

Run it after make_fake_data and build_frontend_data; it takes the members from the built
users.json. Nothing here comes from a real chat.

    python -m analysis.utils.make_fake_topics --data analysis/out_frontend
    python -m analysis.publish_site
"""

import argparse
import json
import random
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from analysis.topic_llm.export import build_topics, score, write_replays, write_topics
from analysis.topic_llm.publish import FOLDED, HIGHLIGHT_PEOPLE, KEY, SHOWN, TIERS
from analysis.utils.make_fake_data import USER_IDS, USERS, YEAR

LAST_DAY = datetime(YEAR, 12, 20)
MEMBER = {name: uid for (name, *_), uid in zip(USERS, USER_IDS)}

# kind, category, who, title, summary, [(part, summary, first day, last day, conversations, [titles])]
# A name in 〈〉 becomes a member.
STORYLINES = [
    ("工作求职", "工作求职", ["阿霁"], "〈阿霁〉从投简历到转正", "年初〈阿霁〉请大家帮忙改简历，四月拿到实习，暑假在新公司换了三次工位，九月通过答辩转正，还给群里补发了红包。", [
        ("改简历与面试", "二月开始投简历，几场面试一场比一场离谱，四月终于等到通知。", "02-03", "04-22", 14, ["简历再帮我看一眼", "面试官迟到二十分钟", "笔试考了脑筋急转弯", "终于等到通知"]),
        ("实习与流动工位", "五月入职，先后坐过走廊、会议室和打印机旁边，八月才有固定工位。", "05-08", "08-28", 22, ["第一天就没有工位", "打印机旁边的新座位", "食堂的酸菜鱼", "固定工位到手"]),
        ("答辩与转正", "九月准备答辩，结果出来那天群里刷了一屏恭喜。", "09-01", "09-25", 7, ["答辩 PPT 改到第八版", "转正了，发红包"]),
        ("边上班边看机会", "十月之后面试变得随缘，但还是会去聊一聊。", "10-09", "12-10", 6, ["随缘面试", "两个 offer 怎么选"])]),
    ("学业科研", "学业科研", ["鹿鸣"], "〈鹿鸣〉的小论文长跑", "上半年〈鹿鸣〉在实验和杂事之间找时间，下半年理清主线后每天写一点，十一月把稿子投了出去。", [
        ("实验与数据", "设备排队、数据返工，慢慢攒出能用的结果。", "01-12", "06-18", 15, ["设备又要排队", "数据终于对上了", "跑了一夜的程序"]),
        ("理清主线", "暑假请导师帮忙梳理思路，把三个小点并成一个故事。", "07-06", "09-20", 9, ["论文主线是什么", "图表重画一遍"]),
        ("每天写一点", "十月起每天固定写两小时，十一月投稿。", "10-08", "11-22", 11, ["今天写了八百字", "参考文献格式", "投出去了"])]),
    ("留学生活", "留学出国", ["七月"], "〈七月〉的交换这一年", "三月落地，〈七月〉从找房子、认超市开始，后来学会了做饭、骑车上学，年底已经在带新来的同学逛城。", [
        ("租房与安家", "看了七套房，最后住进一间带小院子的合租屋。", "03-02", "05-16", 16, ["看房看到第七套", "暖气不热", "新室友来自四个国家"]),
        ("做饭与超市", "从煮糊面条到能请客。", "03-20", "11-28", 19, ["半价区的规律", "面条又煮糊了", "请室友吃火锅"]),
        ("上课与小组作业", "小组作业的时差比课程本身更难。", "04-11", "12-04", 13, ["小组作业没人回消息", "第一次课堂展示"]),
        ("周末出去走走", "坐慢车去海边，看了两次日落。", "05-23", "10-25", 8, ["慢车去海边", "忘带充电器的旅行"])]),
    ("学业科研", "学业科研", ["深海"], "〈深海〉读博的第三年", "〈深海〉这一年带了两个本科生，自己也把开题之后的第一篇文章改到了录用。", [
        ("返修与录用", "两轮返修，六月录用。", "01-20", "06-12", 9, ["审稿人二号", "补了一组实验", "录用邮件"]),
        ("带本科生", "从解释环境配置开始。", "03-15", "11-20", 8, ["环境又装坏了", "学弟的第一张图"])]),
    ("工作求职", "工作求职", ["老陈"], "〈老陈〉换工作记", "〈老陈〉从三月开始看机会，八月入职新公司，通勤缩短到二十分钟。", [
        ("看机会", "下班后面试，周末复盘。", "03-05", "07-18", 10, ["下班赶去面试", "薪资怎么谈"]),
        ("新公司", "新同事、新流程，还有一只公司猫。", "08-03", "12-12", 9, ["公司有只猫", "流程表单有十一页"])]),
    ("健康健身", "健康运动", ["Kiwi"], "〈Kiwi〉的跑步计划", "春天从三公里开始，十月跑完了第一个半马。", [
        ("从三公里开始", "下班夜跑，配速慢慢上来。", "03-08", "06-28", 12, ["三公里打卡", "新跑鞋磨脚", "夜跑偶遇同事"]),
        ("备战半马", "夏天改成早起跑，十月完赛。", "07-12", "10-18", 11, ["五点半的操场", "半马完赛"])]),
    ("活动", "出行旅行", [], "国庆古城之行", "从八月的一句“要不要出去玩”开始，九个人在国庆凑到了一起，看日出、逛夜市，回来之后照片发了整整一周。", [
        ("组队与抢票", "拉小群、定行程、守着整点抢票。", "08-16", "09-27", 10, ["要不要出去玩", "抢票战况", "行程表第三版"]),
        ("路上", "堵车、日出、夜市和迷路。", "09-30", "10-05", 12, ["堵在收费站", "凌晨四点看日出", "夜市吃到第五家", "有人走丢了"]),
        ("返程与照片", "照片太多，精修排队。", "10-06", "10-14", 5, ["照片精修排队中", "下次去哪"])]),
    ("活动", "游戏", [], "周五开黑小队", "几乎每个周五都有人喊开黑，战绩起起落落，人倒是越来越齐。", [
        ("春季赛季", "新赛季重新排位。", "01-09", "05-29", 13, ["今晚三缺一", "连败七把", "新赛季冲分"]),
        ("秋冬赛季", "换了新游戏，老规矩不变。", "08-21", "12-18", 12, ["换个游戏试试", "语音里有人睡着了"])]),
    ("事件", "时事", [], "夏天的那场世界杯", "六月到七月，群里熬夜看球、猜比分，决赛那晚聊到了天亮。", [
        ("小组赛", "冷门一个接一个。", "06-11", "06-27", 9, ["又爆冷了", "猜比分接龙"]),
        ("淘汰赛到决赛", "熬夜的人越来越多。", "06-29", "07-20", 10, ["点球大战", "决赛夜"])]),
    ("旅行出差", "出行旅行", ["泡泡"], "〈泡泡〉的海岛自由行", "五月〈泡泡〉一个人去了海岛，住民宿、学潜水，晒黑了两个色号。", [
        ("", "", "05-02", "05-12", 8, ["民宿老板送的椰子", "潜水第一课", "晒黑了"])]),
    ("爱好", "影视书籍", ["林小满"], "〈林小满〉的追番笔记", "每个季度一张片单，看完就在群里写短评。", [
        ("", "", "01-15", "11-26", 14, ["一月新番第一印象", "第二季比第一季好", "年度片单投票"])]),
    ("感情家庭", "感情婚恋", ["周周"], "〈周周〉办婚礼", "六月领证，十月办婚礼，群里包了一整桌。", [
        ("", "", "06-06", "10-24", 12, ["领证了", "请柬选哪一版", "婚礼现场直播"])]),
    ("爱好", "科技", ["小北"], "〈小北〉的自建小服务器", "从一台旧笔记本开始，折腾出了相册、网盘和一堆告警。", [
        ("", "", "02-14", "12-02", 13, ["旧笔记本改服务器", "硬盘响了一夜", "半夜收到告警"])]),
    ("生活", "生活琐事", ["栗子"], "〈栗子〉搬家与养猫", "七月搬家，八月捡到一只猫，之后群里多了很多猫照片。", [
        ("", "", "07-04", "12-15", 16, ["搬家车迟到", "楼下捡到一只猫", "猫把花盆推下去了", "猫会开门"])]),
    ("旅行出差", "出行旅行", ["Mr.吴"], "〈Mr.吴〉一周三城出差", "三天换两个酒店，靠便利店续命。", [
        ("", "", "04-13", "04-19", 4, ["高铁上开会", "酒店早餐测评"])]),
    ("学业科研", "学业科研", ["苏打"], "〈苏打〉考研上岸", "三月复试，四月录取。", [
        ("", "", "02-20", "04-10", 5, ["复试准备什么", "录取了"])]),
]

# Most storylines of a real year are small: they have no lane and only a line in their months.
# kind, category, who, title, first day, last day, [(title, summary)]; one conversation each, evenly spread
SMALL_STORYLINES = [
    ("爱好", "健康运动", ["云朵"], "〈云朵〉学游泳", "05-06", "08-19", [("憋气憋了十秒", "〈云朵〉第一节课只学会了憋气，教练说已经很好。"), ("终于能换气了", "换气成功三次，第四次喝了一口水。"), ("游完五十米", "〈云朵〉游完一个来回，在岸上躺了半小时。"), ("泳镜又起雾", "〈A〉推荐了防雾喷雾，〈云朵〉说口水更好用。")]),
    ("生活", "购物消费", ["老陈"], "〈老陈〉买相机", "03-05", "06-21", [("全画幅还是半画幅", "〈老陈〉列了一张对比表，群里投票投出了平局。"), ("二手相机见面交易", "卖家迟到一小时，顺手多送了一个镜头盖。"), ("第一卷照片", "拍了两百张，一半是自家的狗。")]),
    ("爱好", "吃喝", ["Kiwi"], "〈Kiwi〉的咖啡豆测评", "01-10", "07-30", [("第一支浅烘豆", "〈Kiwi〉喝出了番茄味，〈A〉只喝出了酸。"), ("手冲壶到货", "水流练了一晚上，厨房像下过雨。"), ("拉花像一片叶子", "〈Kiwi〉坚持那是天鹅。"), ("豆子喝到三点", "一天四杯，凌晨三点还在群里聊天。"), ("年中排行榜", "十二支豆子排了名次，便利店的那支意外进了前三。")]),
    ("生活", "生活琐事", ["Mr.吴"], "〈Mr.吴〉装修新家", "02-08", "10-12", [("插座到底留几个", "〈Mr.吴〉算出客厅要十九个插座，设计师沉默了。"), ("瓷砖颜色选错了", "样品是灰的，贴上去是绿的，最后决定就叫森林风。"), ("第一次开火", "新厨房的第一道菜是泡面，加了两个蛋。"), ("沙发进不了电梯", "四个人搬了十七层，〈A〉说第二天手抬不起来。")]),
    ("旅行出差", "出行旅行", ["林小满"], "〈林小满〉的周末古镇行", "04-04", "04-06", [("末班车只剩两张票", "〈林小满〉抢到票时离开车还有二十分钟。"), ("古镇只有一家店开门", "淡季的好处是整条街都归自己。"), ("带回来六斤糕点", "群里报名分糕点，半天就分完了。")]),
    ("学业科研", "学业科研", ["小北"], "〈小北〉考驾照", "03-11", "09-08", [("科目一差一分", "〈小北〉说题库里没有这道题。"), ("倒车入库靠感觉", "教练换了三种说法，〈小北〉最后靠一棵树对准了。"), ("路考一次过", "〈小北〉第一件事是把头像换成了驾照。")]),
    ("活动", "吃喝", [], "端午约饭", "06-08", "06-19", [("约饭先定在哪", "六个人报了七家店，最后抽签。"), ("端午饭桌现场直播", "到场的发照片，没到场的发表情，一条鱼被拍了二十张。"), ("AA算了三遍", "差的那两块钱至今没有找到。")]),
    ("活动", "游戏", [], "桌游之夜", "08-01", "11-07", [("第一次凑齐八个人", "规则讲了四十分钟，开局十分钟就结束了。"), ("狼人杀复盘到半夜", "〈A〉坚持自己不是狼，三天后才承认。"), ("新桌游到货", "说明书有四十页，〈A〉负责看完。")]),
    ("事件", "科技", [], "群机器人上线记", "02-19", "05-27", [("机器人只会说早安", "一上午说了十四次，被禁言一小时。"), ("机器人学会接梗", "第一次接对的时候，群里安静了五秒。"), ("机器人下线了", "服务器到期，大家给它发了一排蜡烛。")]),
    ("工作求职", "工作求职", ["苏打"], "〈苏打〉找暑期实习", "04-21", "06-30", [("海投第一周", "〈苏打〉投了三十家，回了两家。"), ("面试前五分钟断网", "用手机热点撑完全程，流量用掉两个 G。"), ("实习第一天", "领到了一把人体工学椅，〈苏打〉宣布不想下班。")]),
    ("爱好", "影视书籍", ["鹿鸣"], "〈鹿鸣〉的电影马拉松", "07-01", "12-06", [("一天看完三部曲", "中间只休息了一次，用来下单晚饭。"), ("影展抢到最后一排", "〈鹿鸣〉说最后一排能看见所有人哭。"), ("年度十佳片单", "列了十二部，拒绝删减。")]),
    ("生活", "健康运动", ["周周"], "〈周周〉早起打卡", "09-01", "11-20", [("连续七天六点起床", "〈周周〉每天发一张日出，角度一模一样。"), ("断在第二十三天", "闹钟响了，〈周周〉没有。"), ("重新开始第一天", "这次改成了七点。")]),
]

# storyline title: {month: (title, summary)}
MONTHS = {
    "〈阿霁〉从投简历到转正": {
        2: ("第一份简历投出去了", "简历改到第五版，〈老陈〉逐行批注，连标点都没放过。"),
        3: ("面试官迟到二十分钟", "一周三场面试，最难的一题是脑筋急转弯，〈阿霁〉居然答对了。"),
        4: ("等到通知", "月底终于收到实习通知，当晚请大家在群里喝了一轮虚拟奶茶。"),
        5: ("入职第一天没有工位", "先坐走廊，再坐会议室，食堂的酸菜鱼成了留下来的理由。"),
        6: ("搬到打印机旁边", "新座位每天伴着打印机上班，〈阿霁〉学会了听声音判断谁又卡纸。"),
        7: ("流动工位第三站", "第三次搬家只用了五分钟，因为东西一直没拆箱。"),
        8: ("有了固定工位", "靠窗，有插座，还能看见公司楼下的猫。"),
        9: ("转正了", "答辩 PPT 改到第八版，结果出来那天〈阿霁〉给群里补发了红包。"),
        10: ("随缘面试", "转正之后心态变好，面试当成聊天，反而拿到了新机会。")},
    "〈鹿鸣〉的小论文长跑": {
        1: ("设备排到半夜", "一月的实验都在晚上做，〈鹿鸣〉和值班的保安混熟了。"),
        3: ("数据终于对上了", "返工两次之后曲线重合，截图发进群里被当成了艺术品。"),
        5: ("跑了一夜的程序", "程序跑到早上六点，〈鹿鸣〉顺便看了一次日出。"),
        7: ("找到论文主线", "三个小点并成一个故事，白板写满了两面。"),
        8: ("图表全部重画", "配色投票由群友决定，蓝色以一票险胜。"),
        10: ("每天写两小时", "从每天三百字写到八百字，月底凑齐了初稿。"),
        11: ("投出去了", "参考文献最后改了一遍，提交成功的截图收获一排鼓掌。")},
    "〈七月〉的交换这一年": {
        3: ("看房看到第七套", "落地第一个月都在看房，最后选中了带小院子的合租屋。"),
        4: ("室友来自四个国家", "暖气修了三次，倒是和室友一起学会了四种语言的“冷”。"),
        5: ("第一次坐慢车去海边", "忘带充电器，一路靠问路，赶上了日落。"),
        6: ("摸清半价区的规律", "晚上七点半是超市的黄金时间，〈七月〉画了一张路线图。"),
        7: ("请室友吃火锅", "底料是行李箱里最重的东西，室友第二天又问了一次什么时候吃。"),
        8: ("第一次课堂展示", "讲完有人鼓掌，〈七月〉说腿抖了全程但没人发现。"),
        9: ("小组作业终于齐人", "跨三个时区开会，最后定在大家都不方便的时间。"),
        10: ("骑车上学", "买了二手自行车，通勤缩短一半，雨衣也派上了用场。"),
        11: ("带新同学逛城", "从看路牌的人变成了指路的人。")},
    "周五开黑小队": {
        1: ("新赛季第一周连败七把", "复盘结论是网络问题，〈Kiwi〉表示自己用的是网线。"),
        2: ("三缺一缺到零点", "最后一个人上线时，前三个已经困了。"),
        3: ("第一次冲上新段位", "截图被设成了一周的群头像。"),
        4: ("语音里有人睡着了", "一局打完才发现〈云朵〉的呼吸声一直在线。"),
        9: ("换了新游戏", "教程打了两小时，规则还是没看懂，但笑得很开心。"),
        10: ("队伍终于满员", "第一次不用在群里喊人。"),
        12: ("年终最后一局", "赢了，全员同意见好就收。")},
    "国庆古城之行": {
        8: ("一句话约成的旅行", "〈泡泡〉问要不要出去玩，三天后行程表已经有了第三版。"),
        9: ("整点抢票", "九个人六台设备，最后抢到票的是网最慢的那台。"),
        10: ("凌晨四点看日出", "堵车、夜市和走丢都算上，照片修了一整周才发完。")},
    "夏天的那场世界杯": {
        6: ("冷门一个接一个", "猜比分接龙没有一个人猜中，奖品顺延到了淘汰赛。"),
        7: ("决赛夜聊到天亮", "点球大战时群里安静了三分钟，然后刷了两百条。")},
    "〈Kiwi〉的跑步计划": {
        3: ("三公里打卡", "新跑鞋磨脚，〈Kiwi〉贴着创可贴跑完了第一周。"),
        4: ("夜跑偶遇同事", "两个人都假装没看见对方，第二天在茶水间笑场。"),
        8: ("五点半的操场", "夏天改成早起跑，操场上只有〈Kiwi〉和一群散步的大爷。"),
        10: ("半马完赛", "最后两公里靠群里的语音加油，奖牌拍了十二张照片。")},
    "〈栗子〉搬家与养猫": {
        7: ("搬家车迟到两小时", "〈栗子〉坐在纸箱上吃完了午饭。"),
        8: ("楼下捡到一只猫", "名字征集了四十个，最后叫它“二楼”。"),
        10: ("猫学会了开门", "把手换成了圆的，猫又花三天研究明白。"),
        12: ("花盆的第三次坠落", "〈栗子〉决定改养仙人掌。")},
}

# A sentence or two about the whole group, beside the picture of the month
OVERVIEW = {
    1: "零点的红包开了年，之后每个周五都有人喊开黑，第一周就连败七把。",
    2: "除夕那晚红包从年夜饭发到零点，手气最差的人发下一个。",
    3: "〈七月〉落地看了七套房，〈阿霁〉一周三场面试，群里同时在聊租金和脑筋急转弯。",
    4: "十二个人半小时晒完人格测试，有三个人一模一样。",
    5: "520的接龙排到了第二天，〈泡泡〉在海岛晒黑了两个色号。",
    6: "世界杯开赛，猜比分接龙没有一个人猜中。",
    7: "决赛夜聊到天亮；台风天，大家轮流报各自城市的风雨。",
    8: "〈栗子〉在楼下捡到一只猫，四十个名字里选了“二楼”。",
    9: "〈老陈〉先晒出高中合影，全群跟着交出了十年前的照片。",
    10: "九个人在国庆凑到一起，凌晨四点看日出，照片修了一整周才发完。",
    11: "凑单算到凌晨，发现直接买更便宜；〈鹿鸣〉的论文投出去了。",
    12: "〈栗子〉的花盆第三次坠落，开黑小队赢下最后一局就收了手。",
}

# For the later conversations about the same thing
AGAIN = ["的后续", "，还没完", "，第二回合", "，有了新进展", "，大家来支招", "，图文直播"]

# day, time, category, starter, members, messages, title, summary
MOMENTS = [
    ("01-01", "00:00", "生活琐事", "林小满", 13, 64, "跨年零点互祝", "零点一到群里刷了一屏新年快乐，〈林小满〉发了第一个红包。"),
    ("02-16", "18:20", "生活琐事", "阿霁", 14, 312, "除夕抢红包", "从年夜饭晒到零点，红包一个接一个，手气最差的人负责发下一个。"),
    ("02-16", "20:05", "影视书籍", "Kiwi", 12, 96, "边看春晚边吐槽", "大家的直播延迟差了四十秒，总有人提前剧透。"),
    ("04-09", "21:30", "群内玩笑", "泡泡", 12, 88, "全群做人格测试", "〈泡泡〉分享了一个人格测试，半小时里十二个人晒了结果，有三个人一模一样。"),
    ("05-20", "20:10", "群内玩笑", "栗子", 13, 43, "520接龙", "〈栗子〉起头的接龙一直排到第二天。"),
    ("07-13", "09:15", "时事", "小北", 13, 116, "台风天各地直播", "从预警到停课，大家轮流报各自城市的风雨。"),
    ("08-09", "22:00", "生活琐事", "云朵", 11, 47, "〈鹿鸣〉的生日", "〈云朵〉发现了生日提醒，祝福一路刷到零点。"),
    ("09-26", "19:30", "群内玩笑", "老陈", 12, 87, "翻出十年前的照片", "〈老陈〉先晒了一张高中合影，之后大家轮流交出自己的黑历史。"),
    ("11-11", "00:20", "购物消费", "周周", 11, 58, "凑单互助会", "满减算到凌晨，最后发现直接买更便宜。"),
]

# category: (weight, [(title, summary)])
LOOSE = {
    "吃喝": (18, [("今天吃什么", "从火锅聊到沙拉，最后各自点了外卖。"), ("奶茶新品测评", "〈A〉试了新品，说像在喝香水。"), ("外卖又送错了", "〈A〉收到了邻居的夜宵，〈B〉建议先吃再说。"), ("晒晚饭", "〈A〉晒了自己做的红烧肉，〈B〉立刻饿了。"), ("咖啡店推荐", "〈A〉找到一家安静的店，插座还很多。")]),
    "群内玩笑": (24, [("表情包接力赛", "〈A〉发了一张表情，之后没有人好好说话。"), ("输入法闹的笑话", "〈A〉打错一个字，被〈B〉记了一整天。"), ("奇怪的路牌", "〈A〉拍到一块路牌，大家轮流解释含义。"), ("冷笑话大会", "〈A〉连讲三个冷笑话，〈B〉请求撤回。"), ("猜猜这是哪里", "〈A〉发了一张模糊的照片，没有一个人猜对。"), ("椅子也想下班", "〈A〉说椅子每到六点就自己往下降，〈B〉认为它比人清醒。"), ("一个逗号的误会", "〈A〉少打一个逗号，〈B〉真的把锅端走了。"), ("电梯里的沉默比赛", "〈A〉和领导一起坐了二十层，两个人都假装在回消息。")]),
    "生活琐事": (18, [("各地降温", "〈A〉穿上了羽绒服，〈B〉那边还在开空调。"), ("早高峰见闻", "〈A〉在地铁上遇到有人带了一把椅子。"), ("快递去哪了", "〈A〉的快递在隔壁城市转了三天。"), ("失眠的人举手", "凌晨两点，〈A〉和〈B〉聊起了小学同学。"), ("空调坏了", "〈A〉靠冰西瓜撑过了一个下午。")]),
    "科技": (10, [("新手机要不要买", "〈A〉算了一笔账，决定再用一年。"), ("AI写的周报", "〈A〉让AI写周报，结果比自己写得还谦虚。"), ("键盘开箱", "〈A〉的新键盘声音像下雨。")]),
    "时事": (8, [("热搜围观", "反转来得太快，〈A〉还没看完就换了一版。"), ("地铁新线开通", "〈A〉第一天就去坐了首班车。")]),
    "学业科研": (8, [("期末周互相打气", "〈A〉还有两门，〈B〉已经开始收拾行李。"), ("组会前夜", "〈A〉凌晨还在改图。")]),
    "工作求职": (7, [("周一综合征", "〈A〉提议把周一改名。"), ("加班到几点", "〈A〉晒了一张空荡荡的办公室。")]),
    "购物消费": (6, [("比价小分队", "〈A〉找到了更便宜的链接，可惜〈B〉昨天刚下单。"), ("二手平台奇遇", "〈A〉的买家要求当面试弹一首曲子。")]),
    "影视书籍": (5, [("周末看什么", "〈A〉推荐了一部老片，〈B〉说看哭了。"), ("不要剧透", "〈A〉刚走出影院就被〈B〉拦住。")]),
    "游戏": (5, [("抽卡战报", "〈A〉十连出了两个，〈B〉决定退群一天。"), ("农场游戏上瘾", "〈A〉在游戏里种了三百棵白菜。")]),
    "健康运动": (4, [("集体拉伸", "〈A〉号召大家站起来活动五分钟。"), ("体检报告", "〈A〉被提醒多喝水。")]),
    "感情婚恋": (4, [("相亲见闻", "对方带了一份 PPT，〈A〉听完了全场。"), ("朋友的婚礼", "〈A〉第一次当伴郎，把戒指放错了口袋。")]),
    "出行旅行": (4, [("周末去哪", "〈A〉想去山里，〈B〉想在家躺着。"), ("误了一班车", "〈A〉在站台上看着车开走。")]),
}


# Title -> lines of (seconds after the one before, speaker, text, more). The speakers are numbers:
# places among the people of the conversation, most talkative first.
REPLAYS = {
    "转正了，发红包": [(0, 0, "昨天下班前通知的，忘了说", {}), (6, 0, "我转正了", {}), (9, 1, "？", {}), (14, 2, "这是能忘的吗", {"echo": 3}),
                 (40, 0, "<红包>", {}), (1500, 1, "谢谢老板，今晚加鸡腿<表情: 坚强>", {})],
    "终于等到通知": [(0, 0, "来了来了来了", {}), (5, 0, "", {"image": "邮件截图，标题写着恭喜"}), (11, 1, "恭喜恭喜", {"echo": 3}),
               (52, 0, "刚才手抖，把邮件归档了，找了五分钟", {}), (20, 1, "先别回，再手抖点了拒绝", {"quote": 3})],
    "第一天就没有工位": [(0, 0, "报到完了，工位还没有", {}), (30, 1, "那你坐哪", {}), (75, 0, "前台说可以先坐一会儿沙发", {}), (8, 1, "沙发也是工位", {})],
    "看房看到第七套": [(0, 0, "第七套，厨房在床边上", {}), (21, 1, "躺着就能做饭", {"echo": 3}), (64, 0, "房东也是这么介绍的", {"quote": 1})],
    "面条又煮糊了": [(0, 0, "", {"image": "一锅看不出是什么的东西"}), (18, 1, "这是面条吗", {"echo": 4}), (33, 0, "上一秒还是", {}),
               (2400, 0, "室友以为我在烧轮胎", {})],
    "小组作业没人回消息": [(0, 0, "小组群里我发了六条，已读零", {}), (24, 1, "你发我们群里，我们回你", {}), (15, 2, "收到", {"echo": 4}), (28, 0, "突然不想交换了，想和你们一组", {})],
}


def replays_of(instances):
    """The made-up chat, for the first conversation with each of the titles."""
    out, used = {}, set()
    names = {uid: name for name, uid in MEMBER.items()}
    for inst in sorted(instances, key=lambda i: i["start"]):
        people, lines = [uid for uid, _ in inst["people"]], REPLAYS.get(inst["title"])
        if not lines or len(people) < 2 or inst["title"] in used:
            continue
        used.add(inst["title"])
        at, told = datetime.strptime(inst["start"], "%Y-%m-%d %H:%M:%S"), []
        for wait, who, text, more in lines:
            at += timedelta(seconds=wait)

            def said(place, later=0):
                uid = people[place % len(people)]
                return {"uid": uid, "name": names[uid] + ("（好好吃饭版）" if place == 0 else ""), "time": f"{at + timedelta(seconds=later):%Y-%m-%d %H:%M:%S}"}

            line = {**said(who), "text": text}
            if "image" in more:
                line["image"] = more["image"]
            if "quote" in more:
                line["quote"] = {k: told[more["quote"]][k] for k in ("name", "text")}
            others = [p for p in range(1, len(people)) if p != who % len(people)][:more.get("echo", 0)]
            if len(others) >= 2:
                line["echo"] = [said(p, 7 * k) for k, p in enumerate(others, 1)]
            told.append(line)
        out[inst["id"]] = told
    return out


def build(seed: int):
    rng = random.Random(seed)
    names = [u[0] for u in USERS]
    chatty = [u[1] for u in USERS]

    def crowd(size, first=()):
        chosen = list(dict.fromkeys(first))
        while len(chosen) < size:
            who = rng.choices(names, weights=chatty)[0]
            if who not in chosen:
                chosen.append(who)
        return chosen

    def fill(text, people):
        for name in names:
            text = text.replace(f"〈{name}〉", f"{{{{{MEMBER[name]}}}}}")
        return text.replace("〈A〉", f"{{{{{MEMBER[people[0]]}}}}}").replace("〈B〉", f"{{{{{MEMBER[people[-1]]}}}}}")

    instances, days = [], defaultdict(lambda: defaultdict(int))

    def add(start, category, people, messages, title, summary, starter):
        messages = max(messages, len(people))
        weights = [rng.random() ** 1.5 + 0.1 for _ in people]
        counts = [1 + int((messages - len(people)) * w / sum(weights)) for w in weights]
        counts[0] += messages - sum(counts)
        day = f"{start:%Y-%m-%d}"
        ident = f"{start:%Y%m%d}-{len(instances)}"
        instances.append({
            "id": ident, "title": fill(title, people), "summary": fill(summary, people), "start": f"{start:%Y-%m-%d %H:%M:%S}",
            "end": f"{start + timedelta(minutes=int(messages * rng.uniform(0.5, 4))):%Y-%m-%d %H:%M:%S}", "day": day,
            "category": category, "messages": messages, "starter": MEMBER[starter],
            "people": sorted(([MEMBER[p], c] for p, c in zip(people, counts)), key=lambda x: -x[1])})
        days[day][category] += messages
        return ident

    def moment(day, hour=None):
        hour = hour if hour is not None else rng.choices(range(24), weights=[4, 2, 1, 0, 0, 0, 0, 1, 2, 3, 3, 4, 5, 3, 3, 3, 3, 4, 5, 6, 8, 9, 8, 6])[0]
        return day.replace(hour=hour, minute=rng.randrange(60), second=rng.randrange(60))

    def date(text):
        return datetime.strptime(f"{YEAR}-{text}", "%Y-%m-%d")

    storylines = []
    for n, (kind, category, about, title, summary, parts) in enumerate(STORYLINES, 1):
        children, own = [], []
        for part, part_summary, first, last, count, titles in parts:
            span = (date(last) - date(first)).days
            offsets = sorted([0, span] + [int(rng.triangular(0, span, span * rng.random())) for _ in range(count - 2)])
            ids = []
            for k, offset in enumerate(offsets):
                people = crowd(rng.randint(2, 7), about)
                nth = k * len(titles) // count
                again = sum(j * len(titles) // count == nth for j in range(k))
                text = titles[nth] + (rng.choice(AGAIN) if again else "")
                ids.append(add(moment(date(first) + timedelta(days=offset)), category, people,
                               int(rng.lognormvariate(2.6, 0.9)) + 3, text,
                               f"〈{people[0]}〉说起{text.rstrip('。')}，〈{people[-1]}〉和大家跟着聊了几句。", rng.choice(people[:2])))
            if part:
                children.append({"title": part, "summary": part_summary, "instances": ids})
            else:
                own = ids
        storylines.append({"id": f"S{n}", "kind": kind, "category": category, "about": [MEMBER[a] for a in about],
                           "title": fill(title, names), "summary": fill(summary, names), "instances": own, "children": children})

    for kind, category, about, title, first, last, told in SMALL_STORYLINES:
        ids = []
        for k, (head, line) in enumerate(told):
            size = 12 if head == "端午饭桌现场直播" else rng.randint(2, 6)
            people = crowd(size, about)
            ids.append(add(moment(date(first) + (date(last) - date(first)) * k / (len(told) - 1)), category, people,
                           int(rng.lognormvariate(2.6, 0.7)) + 3 + size * 3, head, line, people[0]))
        storylines.append({"id": f"S{len(storylines) + 1}", "kind": kind, "category": category, "about": [MEMBER[a] for a in about],
                           "title": fill(title, names), "summary": fill(told[-1][1], names), "instances": ids, "children": []})

    for day, clock, category, starter, size, messages, title, summary in MOMENTS:
        start = datetime.strptime(f"{YEAR}-{day} {clock}", "%Y-%m-%d %H:%M")
        add(start, category, crowd(size, [starter]), messages, title, summary, starter)

    day = datetime(YEAR, 1, 1)
    while day <= LAST_DAY:
        for _ in range(max(0, int(rng.gauss(8 if day.weekday() >= 5 else 6, 3)))):
            category = rng.choices(list(LOOSE), weights=[w for w, _ in LOOSE.values()])[0]
            people = crowd(min(rng.choice([2, 2, 3, 3, 4, 5, 6, 8]), 8))
            title, summary = rng.choice(LOOSE[category][1])
            add(moment(day), category, people, int(rng.lognormvariate(1.8, 0.9)) + 1, title, summary, people[0])
        day += timedelta(days=1)

    # In place of the model: the storylines by their number of conversations, the rest by people and categories
    by_id = {i["id"]: i for i in instances}
    in_storyline = {i for s in storylines for part in [s, *s["children"]] for i in part["instances"]}
    months = {}
    for month, text in OVERVIEW.items():
        key = f"{YEAR}-{month:02d}"
        told, rest = [], []
        titles = [title for *_, title, _, _ in STORYLINES] + [title for _, _, _, title, *_ in SMALL_STORYLINES]
        for s, title in zip(storylines, titles):
            own = [by_id[i] for part in [s, *s["children"]] for i in part["instances"] if by_id[i]["day"].startswith(key)]
            if month in MONTHS.get(title, {}):
                head, line = MONTHS[title][month]
                told.append((len(own), {"storyline": s["id"], "from": [i["id"] for i in own], "title": fill(head, names), "summary": fill(line, names)}))
            elif own:
                best = max(own, key=score)
                rest.append((score(best), {"storyline": s["id"], "from": [best["id"]], "title": best["title"], "summary": best["summary"]}))
        told = [entry for _, entry in sorted(told, key=lambda t: -t[0])]
        loose = {}
        for inst in sorted((i for i in instances if i["day"].startswith(key) and i["id"] not in in_storyline), key=score, reverse=True):
            loose.setdefault(inst["id"] if len(inst["people"]) >= HIGHLIGHT_PEOPLE else inst["category"], inst)
        rest += [(score(i), {"storyline": None, "from": [i["id"]], "title": i["title"], "summary": i["summary"]}) for i in list(loose.values())[:8]]
        keys = min(max(len(told), TIERS[KEY][0]), TIERS[KEY][1])
        months[key] = {"overview": {"text": fill(text, names)}, "items": [
            {**entry, "tier": KEY if n < keys else SHOWN if n < keys + TIERS[SHOWN][1] else FOLDED}
            for n, entry in enumerate(told + [entry for _, entry in sorted(rest, key=lambda r: -r[0])])]}
    return instances, storylines, {d: dict(days[d]) for d in sorted(days)}, months


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="analysis/out_frontend", help="data directory with the fake users.json")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    users = json.loads((Path(args.data) / "users.json").read_text(encoding="utf-8"))
    if not {str(uid) for uid in USER_IDS} <= set(users):
        raise SystemExit(f"{args.data}/users.json is not from make_fake_data; not writing made-up topics next to it")
    topics = build_topics(*build(args.seed))
    write_topics(args.data, topics)
    write_replays(args.data, replays_of(topics["instances"]))
    print(f"[done] {len(topics['storylines'])} storylines, {len(topics['instances'])} conversations, {len(topics['highlights'])} highlights")


if __name__ == "__main__":
    main()
