export interface MetaData {
  group_id: number;
  total_messages: number;
  start_timestamp: string | null;
  end_timestamp: string | null;
  total_topics: number;
  total_users: number;
  has_global_stats?: boolean;
}

export interface Topic {
  topic_id: number;
  title: string;
  summary: string;
  start_ts: string;
  end_ts: string;
  message_count: number;
  participant_count: number;
  participants: number[]; // User IDs
  top_speaker?: number;
  intensity?: number;
  hot_reply?: number; // Message ID
  category?: string;
  sentiment_score?: number;
  keywords?: Record<string, number>;
}

export interface UserAward {
  user_id: number;
  title: string;
  comment: string;
}

export interface UserStats {
  message_count: number;
  topic_participation_count: number;
  reply_received_count: number;
  longest_gap_break?: number;
  award?: UserAward;
}

export interface User {
  user_id: number; // In JSON keys are strings, but we might parse them
  nickname?: string;
  stats: UserStats;
}

export interface GraphNode {
  id: string; // User ID
  name: string;
  val?: number; // Size/Importance (Optional now)
  category?: number;
}

export interface GraphLink {
  source: string;
  target: string;
  value?: number; // Weight
  weight?: number; // Backend uses "weight"
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphLink[];
}

export interface SearchResult {
  topic_id: number;
  title: string;
  summary: string;
}

export interface GlobalStats {
  daily_counts: Record<string, number>;
  monthly_counts: Record<string, number>;
  hourly_heatmap: Record<string, number>; // "0": 123, "1": 456...
}

// Map structure for users.json
export interface UserMap {
  [key: string]: {
    nickname?: string;
    message_count: number;
    topic_participation_count: number;
    reply_received_count: number;
    longest_gap_break?: number;
    award?: UserAward;
  };
}
