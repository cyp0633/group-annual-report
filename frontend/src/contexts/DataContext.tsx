import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import type { 
  MetaData, 
  Topic, 
  GalaxySegment,
  UserMap, 
  GraphData,
  GlobalStats,
  TopicMetricsExtra,
  UserPersona,
  MessagingStyle,
  Centrality,
  TopicLoyalty,
  AchievementStats,
  MediaStats,
  UserActivityMetricsMap,
  MonthlyWordCloudMap,
  YearlyUserWordCloudMap,
  UserAnnualSummaryMap,
  IllustrationManifest,
  TimeRhythm
} from '../types/data';

interface DataContextType {
  meta: MetaData | null;
  timeline: Topic[];
  galaxySegments: GalaxySegment[];
  users: UserMap;
  graphData: GraphData | null;
  globalStats: GlobalStats | null;
  topicMetricsExtra: Record<string, TopicMetricsExtra> | null;
  userPersona: Record<string, UserPersona> | null;
  userMessagingStyle: Record<string, MessagingStyle> | null;
  socialCentrality: Record<string, Centrality> | null;
  topicLoyalty: Record<string, TopicLoyalty> | null;
  achievements: AchievementStats | null;
  topicKeywords: Record<string, string[]> | null;
  mediaStats: MediaStats | null;
  monthlyWordcloud: MonthlyWordCloudMap | null;
  userWordcloudYearly: YearlyUserWordCloudMap | null;
  userActivityMetrics: UserActivityMetricsMap | null;
  userCheckInStreakDays: Record<string, number> | null;
  userAnnualSummaries: UserAnnualSummaryMap | null;
  hallOfFame: any | null;
  illustrations: IllustrationManifest | null;
  timeRhythm: TimeRhythm | null;
  isLoading: boolean;
  error: string | null;
  loadGraphData: () => Promise<void>;
  loadGlobalStats: () => Promise<void>;
  loadTopicMetricsExtra: () => Promise<void>;
  loadUserPersona: () => Promise<void>;
  loadUserMessagingStyle: () => Promise<void>;
  loadSocialCentrality: () => Promise<void>;
  loadTopicLoyalty: () => Promise<void>;
  loadAchievements: () => Promise<void>;
  loadTopicKeywords: () => Promise<void>;
  loadMediaStats: () => Promise<void>;
  loadMonthlyWordcloud: () => Promise<void>;
  loadUserWordcloudYearly: () => Promise<void>;
  loadUserActivityMetrics: () => Promise<void>;
  loadUserCheckInStreakDays: () => Promise<void>;
  loadUserAnnualSummaries: () => Promise<void>;
  loadHallOfFame: () => Promise<void>;
  loadIllustrations: () => Promise<void>;
  loadTimeRhythm: () => Promise<void>;
}

const DataContext = createContext<DataContextType>({} as DataContextType);

export const DataProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [meta, setMeta] = useState<MetaData | null>(null);
  const [timeline, setTimeline] = useState<Topic[]>([]);
  const [galaxySegments, setGalaxySegments] = useState<GalaxySegment[]>([]);
  const [users, setUsers] = useState<UserMap>({});
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [globalStats, setGlobalStats] = useState<GlobalStats | null>(null);
  const [topicMetricsExtra, setTopicMetricsExtra] = useState<Record<string, TopicMetricsExtra> | null>(null);
  const [userPersona, setUserPersona] = useState<Record<string, UserPersona> | null>(null);
  const [userMessagingStyle, setUserMessagingStyle] = useState<Record<string, MessagingStyle> | null>(null);
  const [socialCentrality, setSocialCentrality] = useState<Record<string, Centrality> | null>(null);
  const [topicLoyalty, setTopicLoyalty] = useState<Record<string, TopicLoyalty> | null>(null);
  const [achievements, setAchievements] = useState<AchievementStats | null>(null);
  const [topicKeywords, setTopicKeywords] = useState<Record<string, string[]> | null>(null);
  const [mediaStats, setMediaStats] = useState<MediaStats | null>(null);
  const [monthlyWordcloud, setMonthlyWordcloud] = useState<MonthlyWordCloudMap | null>(null);
  const [userWordcloudYearly, setUserWordcloudYearly] = useState<YearlyUserWordCloudMap | null>(null);
  const [userActivityMetrics, setUserActivityMetrics] = useState<UserActivityMetricsMap | null>(null);
  const [userCheckInStreakDays, setUserCheckInStreakDays] = useState<Record<string, number> | null>(null);
  const [userAnnualSummaries, setUserAnnualSummaries] = useState<UserAnnualSummaryMap | null>(null);
  const [hallOfFame, setHallOfFame] = useState<any | null>(null);
  const [illustrations, setIllustrations] = useState<IllustrationManifest | null>(null);
  const [timeRhythm, setTimeRhythm] = useState<TimeRhythm | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Track in-flight loads so repeated calls share the same promise instead of re-fetching
  const loadingPromises = useRef<Record<string, Promise<void> | undefined>>({});

  const runOnce = (key: string, alreadyLoaded: boolean, loader: () => Promise<void>) => {
    if (alreadyLoaded) return Promise.resolve();
    if (loadingPromises.current[key]) return loadingPromises.current[key];

    const promise = (async () => {
      try {
        await loader();
      } finally {
        delete loadingPromises.current[key];
      }
    })();

    loadingPromises.current[key] = promise;
    return promise;
  };

  const ymdToDayNumber = (ymd: string): number | null => {
    // ymd is expected: YYYY-MM-DD
    const m = ymd.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (!m) return null;
    const year = Number(m[1]);
    const month = Number(m[2]);
    const day = Number(m[3]);
    if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) return null;
    return Math.floor(Date.UTC(year, month - 1, day) / 86400000);
  };

  useEffect(() => {
    const loadCoreData = async () => {
      try {
        setIsLoading(true);
        // 并行加载核心数据
        const [metaRes, timelineRes, usersRes, galaxyRes] = await Promise.all([
          fetch('/data/meta.json'),
          fetch('/data/timeline.json'),
          fetch('/data/users.json'),
          fetch('/data/galaxy_segments.json')
        ]);

        if (!metaRes.ok || !timelineRes.ok || !usersRes.ok) {
          // If files are missing (e.g. first run), we might want to fail gracefully
          // But for now, let's assume they exist or we handle the 404
          throw new Error('Failed to load core data files. Make sure pipeline has run.');
        }

        const metaData = await metaRes.json();
        const rawTimelineData = await timelineRes.json();
        const usersData = await usersRes.json();
        let rawGalaxySegments: any[] = [];
        if (galaxyRes.ok) {
          const ct = galaxyRes.headers.get('content-type') || '';
          if (ct.includes('application/json')) {
            try {
              rawGalaxySegments = await galaxyRes.json();
            } catch (e) {
              console.warn('Failed to parse galaxy_segments.json, falling back to empty list');
            }
          }
        }

        // Transform raw timeline data to match Topic interface
        // Fix field mismatches: messages -> message_count, participants_count -> participant_count
        const transformedTimeline: Topic[] = Array.isArray(rawTimelineData) ? rawTimelineData.map((item: any) => ({
          ...item,
          message_count: item.messages || item.message_count || 0,
          participant_count: item.participants_count || item.participant_count || 0,
          participants: item.participants || [] 
        })) : [];

        const transformedGalaxySegments: GalaxySegment[] = Array.isArray(rawGalaxySegments)
          ? rawGalaxySegments.map((item: any) => ({
              ...item,
              message_count: item.message_count || item.messages || 0,
            }))
          : [];

        setMeta(metaData);
        setTimeline(transformedTimeline);
        setGalaxySegments(transformedGalaxySegments);
        setUsers(usersData);
      } catch (err) {
        console.error("Data loading error:", err);
        setError(err instanceof Error ? err.message : 'Unknown error');
      } finally {
        setIsLoading(false);
      }
    };

    loadCoreData();
  }, []);

  const loadGraphData = async () => runOnce('graphData', !!graphData, async () => {
    try {
      const res = await fetch('/data/graph_data.json');
      const data = await res.json();
      setGraphData(data);
    } catch (err) {
      console.error("Failed to load graph data", err);
    }
  });

  const loadGlobalStats = async () => runOnce('globalStats', !!globalStats, async () => {
    try {
      const res = await fetch('/data/global_stats.json');
      if (res.ok) {
        const data = await res.json();
        setGlobalStats(data);
      }
    } catch (err) {
      console.error("Failed to load global stats", err);
    }
  });

  const loadTopicMetricsExtra = async () => runOnce('topicMetricsExtra', !!topicMetricsExtra, async () => {
    try {
      const res = await fetch('/data/topic_metrics_extra.json');
      if (res.ok) {
        const data = await res.json();
        setTopicMetricsExtra(data);
      }
    } catch (err) {
      console.error("Failed to load topic metrics extra", err);
    }
  });

  const loadUserPersona = async () => runOnce('userPersona', !!userPersona, async () => {
    try {
      const res = await fetch('/data/user_persona.json');
      if (res.ok) {
        const data = await res.json();
        setUserPersona(data);
      }
    } catch (err) {
      console.error("Failed to load user persona", err);
    }
  });

  const loadUserMessagingStyle = async () => runOnce('userMessagingStyle', !!userMessagingStyle, async () => {
    try {
      const res = await fetch('/data/user_messaging_style.json');
      if (res.ok) {
        const data = await res.json();
        setUserMessagingStyle(data);
      }
    } catch (err) {
      console.error("Failed to load user messaging style", err);
    }
  });

  const loadSocialCentrality = async () => runOnce('socialCentrality', !!socialCentrality, async () => {
    try {
      const res = await fetch('/data/social_centrality.json');
      if (res.ok) {
        const data = await res.json();
        setSocialCentrality(data);
      }
    } catch (err) {
      console.error("Failed to load social centrality", err);
    }
  });

  const loadTopicLoyalty = async () => runOnce('topicLoyalty', !!topicLoyalty, async () => {
    try {
      const res = await fetch('/data/topic_loyalty.json');
      if (res.ok) {
        const data = await res.json();
        setTopicLoyalty(data);
      }
    } catch (err) {
      console.error("Failed to load topic loyalty", err);
    }
  });

  const loadAchievements = async () => runOnce('achievements', !!achievements, async () => {
    try {
      const res = await fetch('/data/achievements.json');
      if (res.ok) {
        const data = await res.json();
        setAchievements(data);
      }
    } catch (err) {
      console.error("Failed to load achievements", err);
    }
  });

  const loadTopicKeywords = async () => runOnce('topicKeywords', !!topicKeywords, async () => {
    try {
      const res = await fetch('/data/topic_keywords.json');
      if (res.ok) {
        const data = await res.json();
        setTopicKeywords(data);
      }
    } catch (err) {
      console.error("Failed to load topic keywords", err);
    }
  });

  const loadMediaStats = async () => runOnce('mediaStats', !!mediaStats, async () => {
    try {
      const res = await fetch('/data/media_stats.json');
      if (res.ok) {
        const data = await res.json();
        setMediaStats(data);
      }
    } catch (err) {
      console.error("Failed to load media stats", err);
    }
  });

  const loadMonthlyWordcloud = async () => runOnce('monthlyWordcloud', !!monthlyWordcloud, async () => {
    try {
      const res = await fetch('/data/wordcloud_monthly.json');
      if (res.ok) {
        const data = await res.json();
        setMonthlyWordcloud(data);
      }
    } catch (err) {
      console.error("Failed to load monthly wordcloud", err);
    }
  });

  const loadUserWordcloudYearly = async () => runOnce('userWordcloudYearly', !!userWordcloudYearly, async () => {
    try {
      const res = await fetch('/data/wordcloud_user_yearly.json');
      if (res.ok) {
        const data = await res.json();
        setUserWordcloudYearly(data);
      }
    } catch (err) {
      console.error("Failed to load yearly user wordcloud", err);
    }
  });

  const loadUserActivityMetrics = async () => runOnce('userActivityMetrics', !!userActivityMetrics, async () => {
    try {
      const res = await fetch('/data/user_activity_metrics.json');
      if (res.ok) {
        const data = await res.json();
        setUserActivityMetrics(data);
      }
    } catch (err) {
      console.error('Failed to load user activity metrics', err);
    }
  });

  const loadUserCheckInStreakDays = async () => runOnce('userCheckInStreakDays', !!userCheckInStreakDays, async () => {
    try {
      // Prefer precomputed streaks (fast, consistent with other pipeline outputs)
      const precomputed = await fetch('/data/user_checkin_streak_days.json');
      if (precomputed.ok) {
        const streaks = await precomputed.json();
        setUserCheckInStreakDays(streaks);
        return;
      }

      // Backward-compatible fallback: compute from enriched_messages.jsonl (can be large)
      const res = await fetch('/data/enriched_messages.jsonl');
      if (!res.ok) return;

      const text = await res.text();
      const lines = text.split(/\r?\n/).filter(Boolean);

      const daySets: Record<string, Set<number>> = {};

      for (const line of lines) {
        try {
          const msg = JSON.parse(line);
          const uid = String(msg.sender_qq);
          const ts: string | undefined = msg.timestamp;
          if (!uid || !ts || typeof ts !== 'string' || ts.length < 10) continue;
          const dayNum = ymdToDayNumber(ts.slice(0, 10));
          if (dayNum === null) continue;
          if (!daySets[uid]) daySets[uid] = new Set<number>();
          daySets[uid].add(dayNum);
        } catch {
          // ignore malformed lines
        }
      }

      const streaks: Record<string, number> = {};
      for (const [uid, set] of Object.entries(daySets)) {
        const days = Array.from(set).sort((a, b) => a - b);
        let best = 0;
        let current = 0;
        let prev: number | null = null;
        for (const d of days) {
          if (prev === null || d === prev + 1) {
            current += 1;
          } else {
            current = 1;
          }
          best = Math.max(best, current);
          prev = d;
        }
        streaks[uid] = best;
      }

      setUserCheckInStreakDays(streaks);
    } catch (err) {
      console.error('Failed to compute user check-in streaks', err);
    }
  });

  const loadUserAnnualSummaries = async () => runOnce('userAnnualSummaries', !!userAnnualSummaries, async () => {
    try {
      const res = await fetch('/data/user_annual_summaries.json');
      if (res.ok) {
        const data = await res.json();
        setUserAnnualSummaries(data);
      }
    } catch (err) {
      console.error("Failed to load user annual summaries", err);
    }
  });

  const loadHallOfFame = async () => runOnce('hallOfFame', !!hallOfFame, async () => {
    try {
      const res = await fetch('/data/hall_of_fame.json');
      if (res.ok) {
        const data = await res.json();
        setHallOfFame(data);
      }
    } catch (err) {
      console.error('Failed to load hall_of_fame', err);
    }
  });

  // Optional: only present when the illustration stage has run. The dev server
  // answers a missing file with index.html, so check the content type too.
  const loadIllustrations = async () => runOnce('illustrations', !!illustrations, async () => {
    try {
      const res = await fetch('/data/illustrations.json');
      const ct = res.headers.get('content-type') || '';
      setIllustrations(res.ok && ct.includes('application/json') ? await res.json() : {});
    } catch (err) {
      console.error('Failed to load illustrations', err);
      setIllustrations({});
    }
  });

  const loadTimeRhythm = async () => runOnce('timeRhythm', !!timeRhythm, async () => {
    try {
      const res = await fetch('/data/time_rhythm.json');
      const ct = res.headers.get('content-type') || '';
      if (res.ok && ct.includes('application/json')) {
        setTimeRhythm(await res.json());
      }
    } catch (err) {
      console.error('Failed to load time_rhythm', err);
    }
  });

  return (
    <DataContext.Provider value={{
      meta,
      timeline,
      galaxySegments,
      users,
      graphData,
      globalStats,
      topicMetricsExtra,
      userPersona,
      userMessagingStyle,
      socialCentrality,
      topicLoyalty,
      achievements,
      topicKeywords,
      mediaStats,
      monthlyWordcloud,
      userWordcloudYearly,
      userActivityMetrics,
      userCheckInStreakDays,
      userAnnualSummaries,
      hallOfFame,
      illustrations,
      timeRhythm,
      isLoading,
      error,
      loadGraphData,
      loadGlobalStats,
      loadTopicMetricsExtra,
      loadUserPersona,
      loadUserMessagingStyle,
      loadSocialCentrality,
      loadTopicLoyalty,
      loadAchievements,
      loadTopicKeywords,
      loadMediaStats,
      loadMonthlyWordcloud,
      loadUserWordcloudYearly,
      loadUserActivityMetrics,
      loadUserCheckInStreakDays,
      loadUserAnnualSummaries,
      loadHallOfFame,
      loadIllustrations,
      loadTimeRhythm,
    }}>
      {children}
    </DataContext.Provider>
  );
};

export const useData = () => useContext(DataContext);
