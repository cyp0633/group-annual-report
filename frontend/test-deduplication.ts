/**
 * Simple test to verify deduplication works correctly
 * Run with: npx tsx test-deduplication.ts
 */

import type { Topic } from './src/types/data';
import { deduplicateTimelineByTopicId, getUniqueTopicIds } from './src/utils/timelineUtils';

// Mock timeline data with duplicates
const mockTimeline: Topic[] = [
  {
    topic_id: 441,
    title: '小提琴课考试紧张氛围',
    summary: 'Summary 1',
    start_ts: '2025-05-26 00:00:00',
    end_ts: '2025-05-31 23:59:59',
    messages: 30,
    message_count: 30,
    participant_count: 11,
    participants: [1, 2, 3],
  },
  {
    topic_id: 441,
    title: '小提琴课考试紧张氛围',
    summary: 'Summary 2',
    start_ts: '2025-06-12 00:00:00',
    end_ts: '2025-06-30 23:59:59',
    messages: 852,
    message_count: 852,
    participant_count: 11,
    participants: [1, 2, 3],
  },
  {
    topic_id: 100,
    title: 'Another Topic',
    summary: 'Summary 3',
    start_ts: '2025-01-01 00:00:00',
    end_ts: '2025-01-31 23:59:59',
    messages: 50,
    message_count: 50,
    participant_count: 5,
    participants: [4, 5, 6],
  },
];

console.log('Original timeline entries:', mockTimeline.length);

const deduplicated = deduplicateTimelineByTopicId(mockTimeline);
console.log('After deduplication:', deduplicated.length);

const uniqueIds = getUniqueTopicIds(mockTimeline);
console.log('Unique topic IDs:', uniqueIds.size, Array.from(uniqueIds));

if (deduplicated.length === 2 && uniqueIds.size === 2) {
  console.log('\n✅ Test passed! Deduplication works correctly.');
} else {
  console.log('\n❌ Test failed! Expected 2 unique topics.');
  process.exit(1);
}
