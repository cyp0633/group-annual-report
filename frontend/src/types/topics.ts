// topics.json and home.json, written by analysis/topic_llm/export.py.
// In titles and summaries a member is written as {{QQ number}}; see PeopleText.

/** One conversation: a stretch of chat about one thing. */
export interface TopicInstance {
  id: string;
  title: string;
  summary: string;
  start: string;
  end: string;
  day: string; // the busiest day, YYYY-MM-DD
  category: string;
  messages: number;
  starter: number | null;
  people: Array<[number, number]>; // [user_id, messages], most first
}

export interface StorylinePart {
  title: string;
  summary: string;
  instances: string[];
}

/** Conversations that follow one another over days or months. */
export interface Storyline extends StorylinePart {
  id: string;
  kind: string;
  category: string;
  about: number[]; // whose story it is; empty for the group's own
  children: StorylinePart[];
  months: Array<{ month: string; title: string; summary: string }>; // YYYY-MM; only those where the plan of the month has it
  start: string;
  end: string;
  count: number; // conversations
  lane: boolean; // long enough for a lane in the picture of the year
  messages: number;
  started: Array<[number, number]>; // [user_id, conversations started]
  talked: Array<[number, number]>; // [user_id, messages]
}

export interface MonthItem {
  id: string;
  tier: 'key' | 'shown' | 'folded'; // told at length, a line, or a line that is seen when the list is opened
  title: string;
  summary: string;
}

/** What goes on the timeline in one month, chosen and written by the model; the most important first. */
export interface MonthPlan {
  text: string; // a sentence or two about the whole group
  // All storylines of the month and the best conversations outside them. The id is that of a
  // conversation, also for a storyline.
  items: MonthItem[];
}

export interface TopicsData {
  range: { start: string; end: string };
  days: Record<string, Record<string, number>>; // day -> category -> messages
  months: Record<string, MonthPlan>; // by YYYY-MM
  storylines: Storyline[];
  highlights: string[]; // with most of the group in them, and not in a storyline that has a lane
  instances: TopicInstance[]; // by start
}

/** One message of a replay, as it was sent. Faces are left as "<表情: 捂脸>"; see messageText. */
export interface ReplayLine {
  uid: number;
  name: string; // the group nickname of that day
  time: string; // YYYY-MM-DD HH:MM:SS
  text: string;
  image?: string; // what a picture showed, in a few words of the model
  quote?: { name: string; text: string }; // the message it answers
  echo?: Array<{ uid: number; name: string; time: string }>; // who said the same after it
}

/** replays.json: instance id -> its best messages. */
export type Replays = Record<string, ReplayLine[]>;

/** home.json: the topics on the landing page. */
export interface HomeTopics {
  stars: TopicStar[];
  constellations: Array<Pick<Storyline, 'id' | 'title'>>; // the main storylines, longest first
  moments: HomeTopic[]; // had most of the group in them; by day
}

export type HomeTopic = Pick<TopicInstance, 'id' | 'title' | 'summary' | 'day' | 'people'>;

export interface TopicStar extends Pick<TopicInstance, 'id' | 'title' | 'summary' | 'day' | 'category' | 'messages'> {
  highlight: boolean;
  storyline: string | null; // the constellation it belongs to
}
