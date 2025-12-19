import type { Topic } from '../types/data';

/**
 * Deduplicate timeline entries by topic_id.
 * 
 * IMPORTANT: timeline.json may contain multiple entries for the same topic_id
 * when a topic spans multiple months. Each entry represents the topic's activity
 * in a specific month. For statistical purposes (like counting total topics,
 * calculating overlaps, etc.), you should deduplicate by topic_id first.
 * 
 * @param timeline - Array of topics (may contain duplicates)
 * @param keepFirst - If true, keeps first occurrence; if false, keeps last occurrence
 * @returns Deduplicated array with unique topic_ids
 */
export function deduplicateTimelineByTopicId(
  timeline: Topic[], 
  keepFirst: boolean = true
): Topic[] {
  if (keepFirst) {
    const seen = new Set<number>();
    return timeline.filter(t => {
      if (seen.has(t.topic_id)) return false;
      seen.add(t.topic_id);
      return true;
    });
  } else {
    // Keep last occurrence
    const seen = new Set<number>();
    const reversed = [...timeline].reverse();
    const deduplicated = reversed.filter(t => {
      if (seen.has(t.topic_id)) return false;
      seen.add(t.topic_id);
      return true;
    });
    return deduplicated.reverse();
  }
}

/**
 * Get unique topic IDs from timeline
 */
export function getUniqueTopicIds(timeline: Topic[]): Set<number> {
  return new Set(timeline.map(t => t.topic_id));
}

/**
 * Group timeline entries by topic_id
 * Useful when you want to see all monthly occurrences of a topic
 */
export function groupTimelineByTopicId(timeline: Topic[]): Map<number, Topic[]> {
  const grouped = new Map<number, Topic[]>();
  timeline.forEach(t => {
    const existing = grouped.get(t.topic_id) || [];
    existing.push(t);
    grouped.set(t.topic_id, existing);
  });
  return grouped;
}
