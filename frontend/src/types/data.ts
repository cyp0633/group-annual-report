export interface MetaData {
  group_id: number;
  total_messages: number;
  start_timestamp: string | null;
  end_timestamp: string | null;
  total_users: number;
  has_global_stats?: boolean;
  withdrawn_message_count?: number;
}

export interface GraphNode {
  id: number;
  name: string;
  sent: number; // times they answered others
  received: number; // times others answered them
}

/** Two members who answered each other; one edge per pair. */
export interface GraphLink {
  source: number;
  target: number;
  weight: number; // forward + back
  forward: number; // source answered target
  back: number;
  replies: number; // how many of them used the reply button
  affinity: number | null; // times the interactions expected from how active both are; null if too few to tell
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphLink[];
}

export interface GlobalStats {
  month_series: Array<{
    month: string;
    message_count: number;
    active_users: number;
    top_speaker?: {
      by_messages: { user_id: number; value: number } | null;
      by_length: { user_id: number; value: number } | null;
    };
  }>;
  top_active_hours: Array<{
    hour: number;
    message_count: number;
  }>;
  avg_message_length: number; // mean of the members' own averages
  reaction_total?: number; // emoji reactions on all messages
  // The same period of the year before, when the input holds it
  previous_year?: {
    start: string;
    end: string;
    total_messages: number;
    total_users: number;
    withdrawn_message_count: number;
    peak_hour: number;
    avg_message_length: number;
    reaction_total: number;
  } | null;
}

// users.json: how to show each member, by QQ number
export type UserMap = Record<string, { nickname?: string; avatar_data_url?: string }>;

export interface MessagingStyle {
  user_id: number;
  avg_message_length_words: number;
  emoji_count: number;
  emoji_density: number;
  question_rate: number;
  reply_rate: number;
  median_reply_latency_seconds: number | null;
  max_consecutive_messages: number;
  chronotype_label: string;
  night_owl_ratio?: number;
}

export interface UserPersona {
  user_id: number;
  active_hours: number[];
  top_quoted_messages: Array<{seq: number; text: string; reference_count: number}>;
}

/**
 * Written by analysis/topic_llm/verdict.py. The cover (one of their own lines, and when they said
 * it) opens the page, the rest closes it. {{QQ number}} stands for a member in all texts.
 */
export type Verdict = {
  cover_title: string;
  cover_intro: string;
  scene: string; // what the illustration shows
} & (
  | { style: '原话集'; quotes: Array<{ month: number; context: string; quote: string }> }
  | { style: '词条'; definition: string; senses: Array<{ label: string; meaning: string; example: string }> }
  | { style: '列传'; after: string; title: string; paragraphs: string[]; comment: string; notes: Array<{ mark: string; text: string }> }
  | { style: '判词诗'; title: string; lines: string[]; notes: Array<{ line: number; text: string }> }
  | { style: '年终鉴定'; summary: string; achievements: string[]; problems: string[]; measures: string[]; conclusion: string }
);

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
    academic_top3: Array<[number, number]>;
  };
}

export interface VoiceTotals {
  count: number;
  total_duration: number; // seconds
  char_count: number; // transcript length: CJK by character, Latin by word
  transcribed_count: number; // voice messages that have a transcript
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

// Written by an optional pipeline stage. URLs point at files under public/,
// e.g. /illus/<uid>/hero.webp. Anything missing is skipped.
export interface UserIllustrations {
  hero?: string;
  chapters?: Record<string, string>; // chapter key (attendance, rhythm, ...) -> URL
}

export interface WordCloudItem {
  term: string;
  count: number; // how often it was said
  weight?: number; // for the size: longer words count more. Files from before 2026-12-24 have it in `count`
}

export type MonthlyWordCloudMap = Record<string, WordCloudItem[]>;

// months.json: what the group called each month (YYYY-MM), and its picture in /data/months/. Written by hand.
export type MonthCovers = Record<string, { name?: string; image?: string }>;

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

/** One member on the rhythm map: mean time of day (minutes since the day start) and log2(weekend / weekday). */
export interface RhythmPoint {
  cx: number;
  cy: number;
}

export interface TimeRhythm {
  day_start_hour: number;
  weekday_names: string[];
  eligibility: { min_messages: number; min_active_days: number };
  group: TimeRhythmGroup | null;
  points: RhythmPoint[]; // ranked members, anonymous
  awards: Partial<Record<TimeAwardKey, TimeAwardEntry[]>>;
}

/** GET /api/report: the private side of one member's report. analysis/publish_site.py writes it. */
/** Emoji reactions a member received. */
export interface UserReactions {
  received: number;
  message_count: number; // messages with at least one
  top_messages: Array<{ text: string; timestamp: string; count: number }>; // two reactions or more
}

export interface ReportPayload {
  qq: string;
  stats: {
    message_count: number;
    reply_received_count: number;
    withdrawn_message_count?: number;
    repeat_count?: number;
    featured_message_count?: number;
  };
  persona: UserPersona | null;
  style: MessagingStyle | null;
  active_days: number | null;
  longest_streak: number | null;
  words: WordCloudItem[];
  media: UserMediaData | null;
  rhythm: TimeRhythmUser | null;
  reactions: UserReactions | null;
  summary: Verdict | null;
  illustrated: boolean; // the verdict has a picture, for usePrivateImage
  illustrations: UserIllustrations;
  // Everyone's figures (this member's too), each list sorted by itself, so nobody can be told from them
  group: {
    message_count: number[];
    style: Record<
      | 'avg_message_length_words'
      | 'reply_rate'
      | 'max_consecutive_messages'
      | 'emoji_density'
      | 'night_owl_ratio'
      | 'median_reply_latency_seconds',
      number[]
    >;
    rhythm: Record<'weekend_ratio' | 'late_nights' | 'early_mornings' | 'work_share', number[]>;
    reactions: number[]; // received
    points: RhythmPoint[]; // the others on the rhythm map
  };
}
