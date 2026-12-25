import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import type { 
  MetaData, 
  UserMap, 
  GraphData,
  GlobalStats,
  MediaStats,
  MonthlyWordCloudMap,
  MonthCovers,
  TimeRhythm
} from '../types/data';
import type { HomeTopics, Replays, TopicsData } from '../types/topics';
import { fetchSiteData } from '../hooks/useLogin';

const isJson = (res: Response) => (res.headers.get('content-type') || '').includes('application/json');

interface DataContextType {
  meta: MetaData | null;
  homeTopics: HomeTopics | null;
  topics: TopicsData | null;
  replays: Replays | null; // null until looked for, and empty when there are none
  topicsMissing: boolean; // looked for topics.json and there is none
  users: UserMap;
  graphData: GraphData | null;
  globalStats: GlobalStats | null;
  mediaStats: MediaStats | null;
  monthlyWordcloud: MonthlyWordCloudMap | null;
  monthCovers: MonthCovers | null;
  hallOfFame: any | null;
  timeRhythm: TimeRhythm | null;
  isLoading: boolean;
  error: string | null;
  loadGraphData: () => Promise<void>;
  loadGlobalStats: () => Promise<void>;
  loadMediaStats: () => Promise<void>;
  loadMonthlyWordcloud: () => Promise<void>;
  loadMonthCovers: () => Promise<void>;
  loadHallOfFame: () => Promise<void>;
  loadTimeRhythm: () => Promise<void>;
  loadTopics: () => Promise<void>;
  loadReplays: () => Promise<void>;
}

const DataContext = createContext<DataContextType>({} as DataContextType);

export const DataProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [meta, setMeta] = useState<MetaData | null>(null);
  const [homeTopics, setHomeTopics] = useState<HomeTopics | null>(null);
  const [topics, setTopics] = useState<TopicsData | null>(null);
  const [replays, setReplays] = useState<Replays | null>(null);
  const [topicsMissing, setTopicsMissing] = useState(false);
  const [users, setUsers] = useState<UserMap>({});
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [globalStats, setGlobalStats] = useState<GlobalStats | null>(null);
  const [mediaStats, setMediaStats] = useState<MediaStats | null>(null);
  const [monthlyWordcloud, setMonthlyWordcloud] = useState<MonthlyWordCloudMap | null>(null);
  const [monthCovers, setMonthCovers] = useState<MonthCovers | null>(null);
  const [hallOfFame, setHallOfFame] = useState<any | null>(null);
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

  useEffect(() => {
    const loadCoreData = async () => {
      try {
        setIsLoading(true);
        // 并行加载核心数据
        const required = async (name: string) => {
          const res = await fetchSiteData(name);
          if (!res.ok) throw new Error('Failed to load core data files. Make sure pipeline has run.');
          return res.json();
        };
        // Optional: only there once the topic steps have run
        const optional = async (name: string) => {
          const res = await fetchSiteData(name);
          return res.ok && isJson(res) ? res.json() : null;
        };
        const [usersData, homeData] = await Promise.all([
          required('users.json'),
          optional('home.json'),
          required('meta.json').then(setMeta), // small, and all that the title of the landing page needs
        ]);

        setHomeTopics(homeData);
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
      const res = await fetchSiteData('graph_data.json');
      if (res.ok) setGraphData(await res.json());
    } catch (err) {
      console.error("Failed to load graph data", err);
    }
  });

  const loadGlobalStats = async () => runOnce('globalStats', !!globalStats, async () => {
    try {
      const res = await fetchSiteData('global_stats.json');
      if (res.ok) {
        const data = await res.json();
        setGlobalStats(data);
      }
    } catch (err) {
      console.error("Failed to load global stats", err);
    }
  });

  const loadMediaStats = async () => runOnce('mediaStats', !!mediaStats, async () => {
    try {
      const res = await fetchSiteData('media_stats.json');
      if (res.ok) {
        const data = await res.json();
        setMediaStats(data);
      }
    } catch (err) {
      console.error("Failed to load media stats", err);
    }
  });

  const loadTopics = async () => runOnce('topics', !!topics, async () => {
    try {
      const res = await fetchSiteData('topics.json');
      if (res.ok && isJson(res)) setTopics(await res.json());
      else setTopicsMissing(true);
    } catch (err) {
      console.error('Failed to load topics', err);
      setTopicsMissing(true);
    }
  });

  // Optional: the timeline has the summaries without them
  const loadReplays = async () => runOnce('replays', !!replays, async () => {
    try {
      const res = await fetchSiteData('replays.json');
      setReplays(res.ok && isJson(res) ? await res.json() : {});
    } catch (err) {
      console.error('Failed to load replays', err);
      setReplays({});
    }
  });

  const loadMonthlyWordcloud = async () => runOnce('monthlyWordcloud', !!monthlyWordcloud, async () => {
    try {
      const res = await fetchSiteData('wordcloud_monthly.json');
      if (res.ok) {
        const data = await res.json();
        setMonthlyWordcloud(data);
      }
    } catch (err) {
      console.error("Failed to load monthly wordcloud", err);
    }
  });

  // Optional: the months do without names and pictures
  const loadMonthCovers = async () => runOnce('monthCovers', !!monthCovers, async () => {
    try {
      const res = await fetchSiteData('months.json');
      if (res.ok && isJson(res)) setMonthCovers(await res.json());
    } catch (err) {
      console.error("Failed to load month covers", err);
    }
  });

  const loadHallOfFame = async () => runOnce('hallOfFame', !!hallOfFame, async () => {
    try {
      const res = await fetchSiteData('hall_of_fame.json');
      if (res.ok) {
        const data = await res.json();
        setHallOfFame(data);
      }
    } catch (err) {
      console.error('Failed to load hall_of_fame', err);
    }
  });

  const loadTimeRhythm = async () => runOnce('timeRhythm', !!timeRhythm, async () => {
    try {
      const res = await fetchSiteData('time_rhythm.json');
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
      homeTopics,
      topics,
      replays,
      topicsMissing,
      users,
      graphData,
      globalStats,
      mediaStats,
      monthlyWordcloud,
      monthCovers,
      hallOfFame,
      timeRhythm,
      isLoading,
      error,
      loadGraphData,
      loadGlobalStats,
      loadMediaStats,
      loadMonthlyWordcloud,
      loadMonthCovers,
      loadHallOfFame,
      loadTimeRhythm,
      loadTopics,
      loadReplays,
    }}>
      {children}
    </DataContext.Provider>
  );
};

export const useData = () => useContext(DataContext);
