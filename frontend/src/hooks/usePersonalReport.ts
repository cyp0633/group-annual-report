import { useEffect, useMemo } from 'react';
import { useData } from '../contexts/DataContext';
import { deduplicateTimelineByTopicId } from '../utils/timelineUtils';
import { QUADRANTS, quadrantOf, rhythmPoints, type RhythmPoint } from '../components/viz/rhythm/rhythm';
import type {
  MessagingStyle,
  TimeAwardKey,
  Topic,
  UserAnnualSummary,
  UserIllustrations,
  UserMap,
  UserMediaData,
  WordCloudItem,
} from '../types/data';

export type UserEntry = UserMap[string];

export interface StyleMetric {
  key: string;
  label: string;
  value: string;
  note: string | null;
}

export interface TopicLine {
  topicId: number;
  title: string;
  month: number | null;
  mine: number | null; // the user's own messages in it, when known
  total: number;
}

export interface Friend {
  uid: string;
  nickname: string;
  avatar?: string;
  shared: number; // topics both took part in
  overlap: number; // Jaccard index of the two topic sets, 0-1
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
  user: UserEntry;
  nickname: string;
  year: string;

  rank: number;
  totalUsers: number;
  beatsByMessages: number;
  activeDays: number | null;
  longestStreak: number | null;
  topicCount: number;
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

  topics: TopicLine[];
  firestarter: number | null;
  revived: number | null;
  loyalty: { label: string; dominantRatio: number } | null;
  words: WordCloudItem[];

  friends: Friend[];
  connections: { count: number; beats: number } | null; // people interacted with directly
  quotes: Array<{ text: string; refs: number }>;

  media: UserMediaData | null;
  badges: Badge[] | null;
  summary: UserAnnualSummary | null;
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

const topicTotal = (t: Topic) =>
  (t as Topic & { total_topic_messages?: number }).total_topic_messages || t.messages || t.message_count || 0;

function styleLabelOf(s: MessagingStyle): string {
  if (s.avg_message_length_words > 30) return '长篇大论者';
  if (s.max_consecutive_messages >= 5) return '连珠炮';
  if (s.median_reply_latency_seconds !== null && s.median_reply_latency_seconds < 60) return '闪电侠';
  if (s.reply_rate > 20) return '互动达人';
  return '随性聊天者';
}

const loyaltyLabel = (score: number) => (score > 0.7 ? '专注型' : score > 0.4 ? '爱好者型' : '全能型');

export function usePersonalReport(uid: string | null): PersonalReportData | null {
  const {
    meta,
    users,
    timeline,
    userPersona,
    userMessagingStyle,
    socialCentrality,
    topicLoyalty,
    userWordcloudYearly,
    userActivityMetrics,
    userCheckInStreakDays,
    userAnnualSummaries,
    mediaStats,
    illustrations,
    timeRhythm,
    loadUserPersona,
    loadUserMessagingStyle,
    loadSocialCentrality,
    loadTopicLoyalty,
    loadUserWordcloudYearly,
    loadUserActivityMetrics,
    loadUserCheckInStreakDays,
    loadUserAnnualSummaries,
    loadMediaStats,
    loadIllustrations,
    loadTimeRhythm,
  } = useData();

  useEffect(() => {
    loadUserPersona();
    loadUserMessagingStyle();
    loadSocialCentrality();
    loadTopicLoyalty();
    loadUserWordcloudYearly();
    loadUserActivityMetrics();
    loadUserCheckInStreakDays();
    loadUserAnnualSummaries();
    loadMediaStats();
    loadIllustrations();
    loadTimeRhythm();
    // The loaders are recreated on every render but each runs only once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return useMemo(() => {
    if (!uid || !users[uid]) return null;
    const user = users[uid];
    const allUsers = Object.values(users);
    const counts = allUsers.map(u => u.message_count);

    // Ranking: tied counts share a rank.
    const sorted = [...counts].sort((a, b) => b - a);
    const rank = sorted.indexOf(user.message_count) + 1;

    // Rhythm and style, each placed against the whole group.
    const persona = userPersona?.[uid];
    const style = userMessagingStyle?.[uid];
    const styles = Object.values(userMessagingStyle || {});
    const hours = persona?.active_hours?.length === 24 ? persona.active_hours : null;
    const peakHour = hours && hours.some(h => h > 0) ? hours.indexOf(Math.max(...hours)) : null;
    const nightRatio = style?.night_owl_ratio ?? null;
    const latencies = styles.map(s => s.median_reply_latency_seconds).filter((x): x is number => x !== null);
    const latencySeconds = style?.median_reply_latency_seconds ?? null;

    const styleMetrics: StyleMetric[] = [];
    if (style) {
      styleMetrics.push({
        key: 'length',
        label: '平均每条',
        value: `${Math.round(style.avg_message_length_words)}字`,
        note: versus(beats(styles.map(s => s.avg_message_length_words), style.avg_message_length_words), '比{p}%的群友话多', '全群话最多'),
      });
      styleMetrics.push({
        key: 'reply',
        label: '回复/引用率',
        value: `${Math.round(style.reply_rate)}%`,
        note: versus(beats(styles.map(s => s.reply_rate), style.reply_rate), '高于{p}%的群友', '全群最高'),
      });
      const streaks = styles.map(s => s.max_consecutive_messages).sort((a, b) => b - a);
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
        note: versus(beats(styles.map(s => s.emoji_density), style.emoji_density), '多于{p}%的群友', '全群最多'),
      });
    }

    // Topics: prefer the user's own message counts per topic.
    const uniqueTopics = deduplicateTimelineByTopicId(timeline);
    const topicById = new Map(uniqueTopics.map(t => [t.topic_id, t]));
    const numericUid = Number(uid);
    const myTopics = uniqueTopics.filter(t => (t.participants || []).includes(numericUid));
    let topics: TopicLine[];
    if (persona?.top_topics?.length) {
      topics = persona.top_topics
        .filter(tt => topicById.has(tt.topic_id))
        .map(tt => {
          const t = topicById.get(tt.topic_id)!;
          return { topicId: t.topic_id, title: t.title, month: monthOf(t.start_ts), mine: tt.message_count, total: topicTotal(t) };
        });
    } else {
      topics = [...myTopics]
        .sort((a, b) => topicTotal(b) - topicTotal(a))
        .map(t => ({ topicId: t.topic_id, title: t.title, month: monthOf(t.start_ts), mine: null, total: topicTotal(t) }));
    }
    topics = topics.slice(0, 5);

    // Friends: Jaccard overlap of topic sets.
    const topicSets: Record<string, Set<number>> = {};
    uniqueTopics.forEach(t => {
      (t.participants || []).forEach(p => {
        (topicSets[String(p)] ||= new Set()).add(t.topic_id);
      });
    });
    const shared: Record<string, number> = {};
    myTopics.forEach(t => {
      (t.participants || []).forEach(p => {
        if (p !== numericUid) shared[String(p)] = (shared[String(p)] || 0) + 1;
      });
    });
    const friends: Friend[] = Object.entries(shared)
      .filter(([other]) => users[other])
      .map(([other, n]) => {
        const union = myTopics.length + (topicSets[other]?.size || 0) - n;
        return {
          uid: other,
          nickname: users[other].nickname || other,
          avatar: users[other].avatar_data_url,
          shared: n,
          overlap: union > 0 ? n / union : 0,
        };
      })
      .sort((a, b) => b.overlap - a.overlap || b.shared - a.shared)
      .slice(0, 4);

    // Time of day, compared with everyone who has a grid of their own
    let rhythm: PersonalRhythm | null = null;
    const tr = timeRhythm;
    const mine = tr?.users[uid];
    if (tr && tr.group && mine?.heatmap) {
      const peers = Object.values(tr.users).filter(u => u.heatmap);
      const ratios = peers.map(u => u.weekend_ratio).filter((x): x is number => x != null);
      const groupCenter = tr.group.center_minute;
      const me: RhythmPoint | null =
        mine.center_minute != null && mine.weekend_ratio != null && mine.weekend_ratio > 0
          ? { cx: mine.center_minute, cy: Math.log2(mine.weekend_ratio) }
          : null;
      const others = rhythmPoints(tr).filter(p => p.uid !== uid);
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
        lateBeats: beats(peers.map(u => u.late_nights), mine.late_nights),
        earlyMornings: mine.early_mornings,
        earlyBeats: beats(peers.map(u => u.early_mornings), mine.early_mornings),
        weekendRatio: mine.weekend_ratio,
        weekendBeats: mine.weekend_ratio != null ? beats(ratios, mine.weekend_ratio) : null,
        workShare: mine.work_share,
        workBeats: beats(peers.map(u => u.work_share), mine.work_share),
        focus: { start: mine.focus.start_hour, share: mine.focus.share },
        quadrant,
        points: others,
        me,
        groupCenter,
        dayStart: tr.day_start_hour,
        awards,
      };
    }

    const centrality = socialCentrality?.[uid];
    const degrees = Object.values(socialCentrality || {}).map(c => c.degree);
    const loyalty = topicLoyalty?.[uid];
    const media = mediaStats?.by_user?.[uid] ?? null;

    const badges: Badge[] | null =
      style && persona
        ? [
            { text: '闪电侠', unlocked: style.median_reply_latency_seconds !== null && style.median_reply_latency_seconds < 60 },
            { text: '话题复燃者', unlocked: persona.reviver_count > 0 },
            {
              text: '3AM俱乐部',
              unlocked: rhythm
                ? rhythm.lateNights >= 10 && rhythm.lateBeats >= 75
                : style.chronotype_label === 'Night Owl',
            },
            { text: '话题发起者', unlocked: persona.firestarter_topics_count >= 5 },
            { text: '连珠炮', unlocked: style.max_consecutive_messages >= 5 },
            { text: '长篇大论', unlocked: style.avg_message_length_words > 30 },
            { text: '话题达人', unlocked: user.topic_participation_count >= 20 },
            { text: '表情包大师', unlocked: style.emoji_density > 0.5 },
            { text: '人气王', unlocked: user.reply_received_count >= 100 },
          ]
        : null;

    const year = (meta?.end_timestamp || meta?.start_timestamp || '').slice(0, 4);

    return {
      uid,
      user,
      nickname: user.nickname || uid,
      year,
      rank,
      totalUsers: allUsers.length,
      beatsByMessages: beats(counts, user.message_count),
      activeDays: userActivityMetrics?.[uid]?.active_days ?? null,
      longestStreak: userCheckInStreakDays?.[uid] ?? null,
      topicCount: user.topic_participation_count,
      repliesReceived: user.reply_received_count,
      featured: user.featured_message_count ?? 0,
      repeats: user.repeat_count ?? 0,
      withdrawn: user.withdrawn_message_count ?? 0,
      hours,
      peakHour,
      chronotype: style?.chronotype_label ?? null,
      nightRatio,
      nightBeats: nightRatio === null ? null : beats(styles.map(s => s.night_owl_ratio ?? 0), nightRatio),
      latencySeconds,
      latencyBeats: latencySeconds === null ? null : beats(latencies, latencySeconds, true),
      style: styleMetrics,
      styleLabel: style ? styleLabelOf(style) : null,
      rhythm,
      topics,
      firestarter: persona?.firestarter_topics_count ?? null,
      revived: persona?.reviver_count ?? null,
      loyalty: loyalty ? { label: loyaltyLabel(loyalty.loyalty_score), dominantRatio: loyalty.dominant_topic_ratio } : null,
      words: (userWordcloudYearly?.[uid] || []).slice(0, 12),
      friends,
      connections: centrality ? { count: centrality.degree, beats: beats(degrees, centrality.degree) } : null,
      quotes: (persona?.top_quoted_messages || []).slice(0, 3).map(q => ({ text: q.text, refs: q.reference_count })),
      media,
      badges,
      summary: userAnnualSummaries?.[uid] ?? null,
      illustrations: illustrations?.[uid] ?? {},
    };
  }, [
    uid, users, timeline, meta, userPersona, userMessagingStyle, socialCentrality, topicLoyalty, userWordcloudYearly,
    userActivityMetrics, userCheckInStreakDays, userAnnualSummaries, mediaStats, illustrations, timeRhythm,
  ]);
}

function monthOf(ts: string | undefined): number | null {
  const m = ts ? Number(ts.slice(5, 7)) : NaN;
  return Number.isFinite(m) && m >= 1 && m <= 12 ? m : null;
}
