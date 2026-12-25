import { useEffect, useMemo } from 'react';
import { useData } from '../contexts/DataContext';
import { indexTopics } from '../components/timeline/topics';
import { personalTopics, type PersonalTopics } from './personalTopics';
import { QUADRANTS, quadrantOf } from '../components/viz/rhythm/rhythm';
import type {
  MessagingStyle,
  TimeAwardKey,
  ReportPayload,
  RhythmPoint,
  UserIllustrations,
  UserMediaData,
  UserReactions,
  Verdict,
  WordCloudItem,
} from '../types/data';

export interface StyleMetric {
  key: string;
  label: string;
  value: string;
  note: string | null;
}

export interface Friend {
  uid: string;
  nickname: string;
  avatar?: string;
  shared: number; // conversations both took part in
  overlap: number; // Jaccard index of the two sets, 0-1
}

/** The person's own time-of-day data (time_rhythm.json), each figure placed against the group. */
export interface PersonalRhythm {
  grid: number[][];
  weekdayNames: string[];
  weekdayDays: number[];
  first: string; // "HH:MM": first message of a typical day
  last: string;
  center: string | null;
  lateNights: number;
  lateBeats: number; // % of members with fewer nights past midnight
  earlyMornings: number;
  earlyBeats: number;
  weekendRatio: number | null;
  weekendBeats: number | null; // % of members less weekend-leaning
  workShare: number;
  workBeats: number;
  focus: { start: number; share: number };
  quadrant: (typeof QUADRANTS)[number] | null;
  // the map: everyone else as anonymous points, plus this person
  points: RhythmPoint[];
  me: RhythmPoint | null;
  groupCenter: number | null;
  dayStart: number;
  awards: Array<{ key: TimeAwardKey; rank: number; value: string }>; // time awards placed in (top 3)
}

export interface Badge {
  text: string;
  unlocked: boolean;
}

export interface PersonalReportData {
  uid: string;
  nickname: string;
  avatar?: string;
  year: string;

  rank: number;
  totalUsers: number;
  beatsByMessages: number;
  messages: number;
  activeDays: number | null;
  longestStreak: number | null;
  repliesReceived: number;
  featured: number;
  repeats: number;
  withdrawn: number;

  hours: number[] | null;
  peakHour: number | null;
  chronotype: string | null;
  nightRatio: number | null;
  nightBeats: number | null;
  latencySeconds: number | null;
  latencyBeats: number | null;
  style: StyleMetric[];
  styleLabel: string | null;
  rhythm: PersonalRhythm | null;

  topics: PersonalTopics | null;
  words: WordCloudItem[];

  friends: Friend[];
  connections: { count: number; beats: number } | null; // direct interactions
  quotes: Array<{ text: string; refs: number }>;
  reactions: (UserReactions & { beats: number }) | null; // emoji reactions received

  media: UserMediaData | null;
  badges: Badge[] | null;
  verdict: Verdict | null;
  illustrated: boolean;
  illustrations: UserIllustrations;
}

/** How many of the other values `v` beats, as a percentage (0-100). */
export function beats(values: number[], v: number, lowerIsBetter = false): number {
  const others = values.length - 1;
  if (others <= 0) return 0;
  const below = values.filter(x => (lowerIsBetter ? x > v : x < v)).length;
  return Math.round((below / others) * 100);
}

/** "比 X% 的群友…" wording, switching to a plain "first in the group" at 100%. */
function versus(pct: number, template: string, top: string): string {
  return pct >= 100 ? top : template.replace('{p}', String(pct));
}

function styleLabelOf(s: MessagingStyle): string {
  if (s.avg_message_length_words > 30) return '长篇大论者';
  if (s.max_consecutive_messages >= 5) return '连珠炮';
  if (s.median_reply_latency_seconds !== null && s.median_reply_latency_seconds < 60) return '闪电侠';
  if (s.reply_rate > 20) return '互动达人';
  return '随性聊天者';
}

/** The report of the member who is logged in, from their own data and the public files. */
export function usePersonalReport(own: ReportPayload | null): PersonalReportData | null {
  const { meta, users, topics: topicsData, graphData, timeRhythm: tr, loadGraphData, loadTopics, loadTimeRhythm } = useData();

  useEffect(() => {
    loadGraphData();
    loadTopics();
    loadTimeRhythm();
    // The loaders are recreated on every render but each runs only once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const index = useMemo(() => (topicsData ? indexTopics(topicsData) : null), [topicsData]);

  return useMemo(() => {
    if (!own) return null;
    const { qq: uid, stats, persona, style, media, group } = own;
    const nickname = users[uid]?.nickname || uid;
    const counts = group.message_count;

    // Ranking: tied counts share a rank.
    const sorted = [...counts].sort((a, b) => b - a);
    const rank = sorted.indexOf(stats.message_count) + 1;

    // Rhythm and style, each placed against the whole group.
    const hours = persona?.active_hours?.length === 24 ? persona.active_hours : null;
    const peakHour = hours && hours.some(h => h > 0) ? hours.indexOf(Math.max(...hours)) : null;
    const nightRatio = style?.night_owl_ratio ?? null;
    const latencySeconds = style?.median_reply_latency_seconds ?? null;

    const styleMetrics: StyleMetric[] = [];
    if (style) {
      styleMetrics.push({
        key: 'length',
        label: '平均每条',
        value: `${Math.round(style.avg_message_length_words)}字`,
        note: versus(beats(group.style.avg_message_length_words, style.avg_message_length_words), '比{p}%的群友话多', '全群话最多'),
      });
      styleMetrics.push({
        key: 'reply',
        label: '回复/引用率',
        value: `${Math.round(style.reply_rate)}%`,
        note: versus(beats(group.style.reply_rate, style.reply_rate), '高于{p}%的群友', '全群最高'),
      });
      const streaks = [...group.style.max_consecutive_messages].sort((a, b) => b - a);
      styleMetrics.push({
        key: 'burst',
        label: '最长连发',
        value: `${style.max_consecutive_messages}条`,
        note: `全群第${streaks.indexOf(style.max_consecutive_messages) + 1}`,
      });
      styleMetrics.push({
        key: 'emoji',
        label: '每条表情',
        value: style.emoji_density.toFixed(2),
        note: versus(beats(group.style.emoji_density, style.emoji_density), '多于{p}%的群友', '全群最多'),
      });
    }

    // Topics, all from the public topics.json
    const topics = index && personalTopics(index, uid);
    const friends: Friend[] = (topics?.shared ?? [])
      .filter(f => users[f.uid])
      .map(f => ({ uid: f.uid, nickname: users[f.uid].nickname || f.uid, avatar: users[f.uid].avatar_data_url, shared: f.count, overlap: f.overlap }))
      .sort((a, b) => b.overlap - a.overlap || b.shared - a.shared)
      .slice(0, 4);
    const often = (values: number[], v: number) => v > 0 && beats(values, v) >= 75;

    // Time of day, compared with everyone who has a grid of their own
    let rhythm: PersonalRhythm | null = null;
    const mine = own.rhythm;
    if (tr && tr.group && mine?.heatmap) {
      const groupCenter = tr.group.center_minute;
      const me: RhythmPoint | null =
        mine.center_minute != null && mine.weekend_ratio != null && mine.weekend_ratio > 0
          ? { cx: mine.center_minute, cy: Math.log2(mine.weekend_ratio) }
          : null;
      const quadrant = me && groupCenter != null ? quadrantOf(me, groupCenter) : null;
      const awards = (Object.entries(tr.awards) as Array<[TimeAwardKey, NonNullable<(typeof tr.awards)[TimeAwardKey]>]>)
        .flatMap(([key, ranking]) => {
          const i = ranking.findIndex(e => String(e.userId) === uid);
          return i >= 0 ? [{ key, rank: i + 1, value: ranking[i].value }] : [];
        })
        .sort((a, b) => a.rank - b.rank);
      rhythm = {
        grid: mine.heatmap,
        weekdayNames: tr.weekday_names,
        weekdayDays: tr.group.weekday_days,
        first: mine.median_first,
        last: mine.median_last,
        center: mine.center,
        lateNights: mine.late_nights,
        lateBeats: beats(group.rhythm.late_nights, mine.late_nights),
        earlyMornings: mine.early_mornings,
        earlyBeats: beats(group.rhythm.early_mornings, mine.early_mornings),
        weekendRatio: mine.weekend_ratio,
        weekendBeats: mine.weekend_ratio != null ? beats(group.rhythm.weekend_ratio, mine.weekend_ratio) : null,
        workShare: mine.work_share,
        workBeats: beats(group.rhythm.work_share, mine.work_share),
        focus: { start: mine.focus.start_hour, share: mine.focus.share },
        quadrant,
        points: group.points,
        me,
        groupCenter,
        dayStart: tr.day_start_hour,
        awards,
      };
    }

    const replies = (graphData?.nodes ?? []).map(node => ({ id: String(node.id), count: node.sent + node.received }));
    const ownReplies = replies.find(node => node.id === uid);

    const badges: Badge[] | null =
      style && persona
        ? [
            { text: '闪电侠', unlocked: style.median_reply_latency_seconds !== null && style.median_reply_latency_seconds < 60 },
            {
              text: '3AM俱乐部',
              unlocked: rhythm
                ? rhythm.lateNights >= 10 && rhythm.lateBeats >= 75
                : style.chronotype_label === 'Night Owl',
            },
            { text: '起头的人', unlocked: !!topics && often(topics.group.started, topics.started) },
            { text: '名场面常客', unlocked: !!topics && topics.scenes.attended >= Math.max(1, topics.scenes.total * 0.7) },
            { text: '连珠炮', unlocked: style.max_consecutive_messages >= 5 },
            { text: '长篇大论', unlocked: style.avg_message_length_words > 30 },
            { text: '哪都有你', unlocked: !!topics && often(topics.group.count, topics.count) },
            { text: '表情包大师', unlocked: style.emoji_density > 0.5 },
            { text: '人气王', unlocked: stats.reply_received_count >= 100 },
          ]
        : null;

    const year = (meta?.end_timestamp || meta?.start_timestamp || '').slice(0, 4);

    return {
      uid,
      nickname,
      avatar: users[uid]?.avatar_data_url,
      year,
      rank,
      totalUsers: counts.length,
      beatsByMessages: beats(counts, stats.message_count),
      messages: stats.message_count,
      activeDays: own.active_days,
      longestStreak: own.longest_streak,
      repliesReceived: stats.reply_received_count,
      featured: stats.featured_message_count ?? 0,
      repeats: stats.repeat_count ?? 0,
      withdrawn: stats.withdrawn_message_count ?? 0,
      hours,
      peakHour,
      chronotype: style?.chronotype_label ?? null,
      nightRatio,
      nightBeats: nightRatio === null ? null : beats(group.style.night_owl_ratio, nightRatio),
      latencySeconds,
      latencyBeats: latencySeconds === null ? null : beats(group.style.median_reply_latency_seconds, latencySeconds, true),
      style: styleMetrics,
      styleLabel: style ? styleLabelOf(style) : null,
      rhythm,
      topics,
      words: own.words,
      friends,
      connections: ownReplies ? { count: ownReplies.count, beats: beats(replies.map(node => node.count), ownReplies.count) } : null,
      quotes: (persona?.top_quoted_messages || []).filter(q => !/^(\s*<[^>]*>\s*)*$/.test(q.text)).slice(0, 3).map(q => ({ text: q.text, refs: q.reference_count })),
      reactions: own.reactions && { ...own.reactions, beats: beats(group.reactions, own.reactions.received) },
      media,
      badges,
      verdict: own.summary?.style ? own.summary : null, // texts of an older kind have no style
      illustrated: own.illustrated,
      illustrations: own.illustrations,
    };
  }, [own, users, index, meta, graphData, tr]);
}
