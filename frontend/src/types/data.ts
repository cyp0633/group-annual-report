export interface MetaData {
  group_id: number;
  total_messages: number;
  start_timestamp: string | null;
  end_timestamp: string | null;
  total_topics: number;
  total_users: number;
  has_global_stats?: boolean;
  withdrawn_message_count?: number;
}

export interface Topic {
  topic_id: number;
  title: string;
  summary: string;
  start_ts: string;
  end_ts: string;
  message_count?: number; // Legacy field name
  messages?: number; // Current field name from topic_stats
  participant_count: number;
  participants: number[]; // User IDs
  top_speaker?: number;
  intensity?: number;
  hot_reply?: number; // Message ID
  category?: string;
  sentiment_score?: number;
  keywords?: Record<string, number>;
}

export interface GalaxySegment {
  topic_id: number;
  ts: string; // mid-point timestamp for plotting
  message_count: number;
  start_ts?: string;
  end_ts?: string;
  title?: string;
  summary?: string;
}

export interface UserStats {
  message_count: number;
  topic_participation_count: number;
  reply_received_count: number;
  longest_gap_break?: number;
  featured_message_count?: number;
}

export interface User {
  user_id: number; // In JSON keys are strings, but we might parse them
  nickname?: string;
  avatar_data_url?: string;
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
  date_series: Array<{
    date: string;
    message_count: number;
    active_users: number;
    active_topics: number;
  }>;
  month_series: Array<{
    month: string;
    message_count: number;
    active_users: number;
    active_topics: number;
    top_speaker?: {
      by_messages: { user_id: number; value: number } | null;
      by_length: { user_id: number; value: number } | null;
    };
  }>;
  hour_heatmap: number[][]; // 7x24 matrix (weekday x hour)
  total_by_hour: number[]; // 24 elements
  top_active_hours: Array<{
    hour: number;
    message_count: number;
  }>;
}

// Map structure for users.json
export interface UserMap {
  [key: string]: {
    nickname?: string;
    message_count: number;
    topic_participation_count: number;
    reply_received_count: number;
    withdrawn_message_count?: number;
    repeat_count?: number;
    longest_gap_break?: number;
    featured_message_count?: number;
    user_id?: number;
    avatar_data_url?: string;
  };
}

export interface MessagingStyle {
  user_id: number;
  avg_message_length_words: number;
  emoji_count: number;
  emoji_density: number;
  question_rate: number;
  exclamation_rate: number;
  reply_rate: number;
  median_reply_latency_seconds: number | null;
  max_consecutive_messages: number;
  chronotype_hour: number;
  chronotype_label: string;
  night_owl_ratio?: number;
}

export interface Centrality {
  user_id: number;
  degree: number;
  betweenness_centrality: number;
  pagerank: number;
}

export interface TopicLoyalty {
  user_id: number;
  loyalty_score: number;
  dominant_topic_id: number;
  dominant_topic_ratio: number;
}

export interface TopicMetricsExtra {
  topic_id: number;
  duration_hours: number;
  revival_count: number;
  top_participants: Array<{user_id: number; message_count: number}>;
}

export interface AchievementStats {
  night_owls_count: number;
  sub_60s_responders_count: number;
  reviver_count: number;
  firestarter_5plus_count: number;
  monologuer_5plus_count: number;
}

export interface UserPersona {
  user_id: number;
  top_topics: Array<{topic_id: number; message_count: number; rank: number}>;
  active_hours: number[];
  firestarter_topics_count: number;
  reviver_count: number;
  top_quoted_messages: Array<{seq: number; text: string; reference_count: number}>;
}

export interface UserActivityMetric {
  user_id: number;
  nickname: string;
  activity_score: number; // 0-100 scale
  message_count: number;
  topic_participation_count: number;
  reply_engagement: number; // replies sent + received
  active_days: number;
  consistency_factor: number; // 0-1 scale
  breakdown: {
    message_score: number;
    topic_score: number;
    engagement_score: number;
    days_score: number;
    consistency_bonus: number; // as percentage
  };
}

// Map structure for user_activity_metrics.json
export interface UserActivityMetricsMap {
  [key: string]: UserActivityMetric;
}

export interface UserAnnualSummary {
  summary_markdown: string;
  one_liner: string;
  keywords: string[];
}

export type UserAnnualSummaryMap = Record<string, UserAnnualSummary>;

export interface MediaStats {
  global: {
    voice_total: number;
    voice_duration_total: number;
    voice_char_total?: number;
    image_total: number;
    share_total: number;
    file_total: number;
    file_size_total: number;
    share_platforms: Record<string, number>;
  };
  rankings: {
    voice_top3: Array<[number, number]>; // [user_id, count]
    voice_chars_top3?: Array<[number, number]>; // [user_id, transcript length]
    voice_duration_top3?: Array<[number, number]>; // [user_id, total seconds]
    image_top3: Array<[number, number]>;
    share_top3: Array<[number, number]>;
    file_top3: Array<[number, number]>;
    academic_top3: Array<[number, number]>;
  };
  by_user: Record<string, UserMediaData>;
  // Present when the input also holds the previous year.
  voice_compare?: VoiceCompare | null;
}

export interface VoiceTotals {
  count: number;
  total_duration: number; // seconds
  char_count: number; // transcript length: CJK by character, Latin by word
  transcribed_count: number; // voice messages that have a transcript
}

export interface VoiceCompare {
  current: { start: string; end: string };
  previous: { start: string; end: string }; // the same span one year earlier
  previous_global: VoiceTotals;
}

export interface UserMediaData {
  voice: {
    count: number;
    total_duration: number;
    max_duration: number;
    char_count?: number;
    transcribed_count?: number;
    previous?: VoiceTotals; // the same period last year
  };
  share: {
    count: number;
    platform_counts: Record<string, number>;
    night_count?: number;
  };
  image: {
    count: number;
  };
  file: {
    count: number;
    total_size: number;
    academic_count?: number;
  };
  awards: string[];
}

// illustrations.json, written by an optional pipeline stage. URLs point at
// files under public/, e.g. /illus/<uid>/hero.webp. Anything missing is skipped.
export interface UserIllustrations {
  hero?: string;
  chapters?: Record<string, string>; // chapter key (attendance, rhythm, ...) -> URL
}

export type IllustrationManifest = Record<string, UserIllustrations>;

export interface WordCloudItem {
  term: string;
  count: number;
}

export type MonthlyWordCloudMap = Record<string, WordCloudItem[]>;
export type YearlyUserWordCloudMap = Record<string, WordCloudItem[]>;

// time_rhythm.json: when the group talks. Weekday index 0 = Monday.
// A "day" runs from day_start_hour (04:00) to 03:59 the next morning.
export interface TimeAwardEntry {
  userId: number;
  nickname: string;
  value: string; // headline, already formatted
  detail: string; // second line, already formatted
  short: string; // a few characters, for runner-up rows
}

export type TimeAwardKey =
  | 'nightOwl'
  | 'earlyBird'
  | 'weekendWarrior'
  | 'weekdayWarrior'
  | 'steady'
  | 'slacker'
  | 'clockwork'
  | 'allDay';

export interface TimeRhythmGroup {
  total_messages: number;
  heatmap: number[][]; // 7 x 24 message counts
  weekday_days: number[]; // how many Mondays, Tuesdays, ... the period holds
  weekday_avg: number[]; // messages per day, by weekday
  hour_profile: { weekday: number[]; weekend: number[] }; // messages per day in each hour
  peak_cell: { weekday: number; hour: number; count: number };
  quietest_hour: { hour: number; per_day: number };
  busiest_weekday: number;
  quietest_weekday: number;
  weekend_ratio: number | null; // per-day weekend / per-day weekday
  night_share: number; // 00:00-04:59
  morning_share: number; // 05:00-08:59
  work_share: number; // Mon-Fri 09:00-17:59
  weekend_share: number;
  median_first: string; // "HH:MM", first message of a typical day
  median_last: string;
  wildest_night: { date: string; count: number } | null; // most messages after midnight
  busy_nights: number;
  silent_days: number;
  focus: { start_hour: number; share: number };
  center_minute: number | null; // mean time of day, minutes since day_start_hour
}

export interface TimeRhythmUser {
  message_count: number;
  active_days: number;
  heatmap: number[][] | null; // null for users with very few messages
  weekend_ratio: number | null;
  night_share: number;
  morning_share: number;
  work_share: number;
  median_first: string;
  median_last: string;
  late_nights: number;
  early_mornings: number;
  weekday_cv: number | null;
  center: string | null; // mean time of day, "HH:MM"
  center_minute: number | null; // minutes since day_start_hour
  peak_hour: number;
  focus: { start_hour: number; share: number };
  effective_hours: number;
  eligible: boolean; // enough messages and days to rank
}

export interface TimeRhythm {
  day_start_hour: number;
  weekday_names: string[];
  eligibility: { min_messages: number; min_active_days: number };
  group: TimeRhythmGroup | null;
  users: Record<string, TimeRhythmUser>;
  awards: Partial<Record<TimeAwardKey, TimeAwardEntry[]>>;
}
