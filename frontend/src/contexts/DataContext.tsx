import React, { createContext, useContext, useEffect, useState } from 'react';
import type { MetaData, Topic, UserMap, GraphData } from '../types/data';

interface DataContextType {
  meta: MetaData | null;
  timeline: Topic[];
  users: UserMap;
  graphData: GraphData | null;
  isLoading: boolean;
  error: string | null;
  loadGraphData: () => Promise<void>;
}

const DataContext = createContext<DataContextType>({} as DataContextType);

export const DataProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [meta, setMeta] = useState<MetaData | null>(null);
  const [timeline, setTimeline] = useState<Topic[]>([]);
  const [users, setUsers] = useState<UserMap>({});
  const [graphData, setGraphData] = useState<GraphData | null>(null);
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

  return (
    <DataContext.Provider value={{ meta, timeline, users, graphData, isLoading, error, loadGraphData }}>
      {children}
    </DataContext.Provider>
  );
};

export const useData = () => useContext(DataContext);

