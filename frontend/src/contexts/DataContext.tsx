import React, { createContext, useContext, useEffect, useState } from 'react';
import type { 
  MetaData, 
  Topic, 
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
  MonthlyWordCloudMap,
  YearlyUserWordCloudMap
} from '../types/data';

interface DataContextType {
  meta: MetaData | null;
  timeline: Topic[];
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
}

const DataContext = createContext<DataContextType>({} as DataContextType);

export const DataProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [meta, setMeta] = useState<MetaData | null>(null);
  const [timeline, setTimeline] = useState<Topic[]>([]);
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
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadCoreData = async () => {
      try {
        setIsLoading(true);
        // 并行加载核心数据
        const [metaRes, timelineRes, usersRes] = await Promise.all([
          fetch('/data/meta.json'),
          fetch('/data/timeline.json'),
          fetch('/data/users.json')
        ]);

        if (!metaRes.ok || !timelineRes.ok || !usersRes.ok) {
          // If files are missing (e.g. first run), we might want to fail gracefully
          // But for now, let's assume they exist or we handle the 404
          throw new Error('Failed to load core data files. Make sure pipeline has run.');
        }

        const metaData = await metaRes.json();
        const rawTimelineData = await timelineRes.json();
        const usersData = await usersRes.json();

        // Transform raw timeline data to match Topic interface
        // Fix field mismatches: messages -> message_count, participants_count -> participant_count
        const transformedTimeline: Topic[] = Array.isArray(rawTimelineData) ? rawTimelineData.map((item: any) => ({
          ...item,
          message_count: item.messages || item.message_count || 0,
          participant_count: item.participants_count || item.participant_count || 0,
          participants: item.participants || [] 
        })) : [];

        setMeta(metaData);
        setTimeline(transformedTimeline);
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

  const loadGraphData = async () => {
    if (graphData) return;
    try {
      const res = await fetch('/data/graph_data.json');
      const data = await res.json();
      setGraphData(data);
    } catch (err) {
      console.error("Failed to load graph data", err);
    }
  };

  const loadGlobalStats = async () => {
    if (globalStats) return;
    try {
      const res = await fetch('/data/global_stats.json');
      if (res.ok) {
        const data = await res.json();
        setGlobalStats(data);
      }
    } catch (err) {
      console.error("Failed to load global stats", err);
    }
  };

  const loadTopicMetricsExtra = async () => {
    if (topicMetricsExtra) return;
    try {
      const res = await fetch('/data/topic_metrics_extra.json');
      if (res.ok) {
        const data = await res.json();
        setTopicMetricsExtra(data);
      }
    } catch (err) {
      console.error("Failed to load topic metrics extra", err);
    }
  };

  const loadUserPersona = async () => {
    if (userPersona) return;
    try {
      const res = await fetch('/data/user_persona.json');
      if (res.ok) {
        const data = await res.json();
        setUserPersona(data);
      }
    } catch (err) {
      console.error("Failed to load user persona", err);
    }
  };

  const loadUserMessagingStyle = async () => {
    if (userMessagingStyle) return;
    try {
      const res = await fetch('/data/user_messaging_style.json');
      if (res.ok) {
        const data = await res.json();
        setUserMessagingStyle(data);
      }
    } catch (err) {
      console.error("Failed to load user messaging style", err);
    }
  };

  const loadSocialCentrality = async () => {
    if (socialCentrality) return;
    try {
      const res = await fetch('/data/social_centrality.json');
      if (res.ok) {
        const data = await res.json();
        setSocialCentrality(data);
      }
    } catch (err) {
      console.error("Failed to load social centrality", err);
    }
  };

  const loadTopicLoyalty = async () => {
    if (topicLoyalty) return;
    try {
      const res = await fetch('/data/topic_loyalty.json');
      if (res.ok) {
        const data = await res.json();
        setTopicLoyalty(data);
      }
    } catch (err) {
      console.error("Failed to load topic loyalty", err);
    }
  };

  const loadAchievements = async () => {
    if (achievements) return;
    try {
      const res = await fetch('/data/achievements.json');
      if (res.ok) {
        const data = await res.json();
        setAchievements(data);
      }
    } catch (err) {
      console.error("Failed to load achievements", err);
    }
  };

  const loadTopicKeywords = async () => {
    if (topicKeywords) return;
    try {
      const res = await fetch('/data/topic_keywords.json');
      if (res.ok) {
        const data = await res.json();
        setTopicKeywords(data);
      }
    } catch (err) {
      console.error("Failed to load topic keywords", err);
    }
  };

  const loadMediaStats = async () => {
    if (mediaStats) return;
    try {
      const res = await fetch('/data/media_stats.json');
      if (res.ok) {
        const data = await res.json();
        setMediaStats(data);
      }
    } catch (err) {
      console.error("Failed to load media stats", err);
    }
  };

  const loadMonthlyWordcloud = async () => {
    if (monthlyWordcloud) return;
    try {
      const res = await fetch('/data/wordcloud_monthly.json');
      if (res.ok) {
        const data = await res.json();
        setMonthlyWordcloud(data);
      }
    } catch (err) {
      console.error("Failed to load monthly wordcloud", err);
    }
  };

  const loadUserWordcloudYearly = async () => {
    if (userWordcloudYearly) return;
    try {
      const res = await fetch('/data/wordcloud_user_yearly.json');
      if (res.ok) {
        const data = await res.json();
        setUserWordcloudYearly(data);
      }
    } catch (err) {
      console.error("Failed to load yearly user wordcloud", err);
    }
  };

  return (
    <DataContext.Provider value={{
      meta,
      timeline,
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
    }}>
      {children}
    </DataContext.Provider>
  );
};

export const useData = () => useContext(DataContext);
