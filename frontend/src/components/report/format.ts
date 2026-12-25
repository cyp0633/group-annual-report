// Wording helpers for the chapter report.

import type { UserMap, Verdict } from '../../types/data';
import { nameOf } from '../timeline/topics';

export const CHAPTER_COLORS = {
  attendance: '#E4572E',
  rhythm: '#F2C14E',
  storylines: '#4FB3BF',
  topics: '#5DB37E',
  people: '#6C9BF2',
  media: '#C58AE0',
  summary: '#ECEAE4',
} as const;

export type ChapterKey = keyof typeof CHAPTER_COLORS;

export function hourLabel(h: number): string {
  const period = h < 6 ? '凌晨' : h < 9 ? '早上' : h < 12 ? '上午' : h < 13 ? '中午' : h < 18 ? '下午' : '晚上';
  const h12 = h > 12 ? h - 12 : h;
  return `${period} ${h12}点`;
}

export function formatLatency(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}秒`;
  if (seconds < 3600) return `${(seconds / 60).toFixed(1)}分钟`;
  return `${(seconds / 3600).toFixed(1)}小时`;
}

export function formatMinutes(seconds: number): string {
  return `${(seconds / 60).toFixed(1)}分钟`;
}

export const CHRONOTYPE_LABELS: Record<string, string> = {
  'Night Owl': '夜猫子',
  'Morning Person': '早起鸟',
  Insomniac: '失眠星人',
  Normal: '作息规律的人',
};

export const PLATFORM_LABELS: Record<string, string> = {
  bilibili: 'B站',
  chat_history: '聊天记录',
  article: '文章',
  xiaohongshu: '小红书',
  wechat_mp: '公众号',
  qq: 'QQ',
  share: '卡片',
  other: '其他',
};

export const AWARD_LABELS: Record<string, string> = {
  voice_king: '语音话痨王',
  voice_author: '语音长篇作家',
  share_master: '外链劳模',
  bilibili_missionary: 'B站传教士',
  xiaohongshu_ambassador: '小红书安利官',
  chat_collector: '聊天记录收藏家',
  night_sharer: '夜间分享怪',
  academic_expert: '学术高人',
};

/** Change against last year as "+52%" / "-10%", or null when there is nothing to compare. */
export function yoy(now: number, before: number): string | null {
  if (before <= 0) return null;
  const pct = Math.round(((now - before) / before) * 100);
  return `${pct >= 0 ? '+' : ''}${pct}%`;
}

/** A chat message for reading: mentions become names, "<表情: 捂脸>" and "<图片>" become "[捂脸]" and "[图片]". */
export function messageText(text: string, users: UserMap): string {
  return text
    .replace(/<AT (\d+)>/g, (_, uid) => `@${nameOf(users, uid)} `)
    .replace(/<表情: ([^<>]+)>/g, '[$1]')
    .replace(/<([^<>]+)>/g, '[$1]')
    .trim();
}

/** How the last chapter announces each style. */
export const VERDICT_KIND: Record<Verdict['style'], string> = {
  原话集: '一组原话',
  词条: '一个词条',
  列传: '一篇列传',
  判词诗: '一首打油诗',
  年终鉴定: '一份年终鉴定',
};
