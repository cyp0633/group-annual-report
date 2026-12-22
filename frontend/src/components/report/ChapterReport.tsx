import { LogOut } from 'lucide-react';
import React, { useEffect, useRef, useState } from 'react';
import html2canvas from 'html2canvas-pro';
import type { PersonalReportData } from '../../hooks/usePersonalReport';
import UserAvatar from '../ui/UserAvatar';
import SiteNav from '../ui/SiteNav';
import { cn } from '../../utils/cn';
import { ChapterSection, Fig, Hl, HourBars, Illustration } from './parts';
import WeekHourGrid, { type WeekHourTheme } from '../viz/rhythm/WeekHourGrid';
import RhythmScatter, { type RhythmScatterTheme } from '../viz/rhythm/RhythmScatter';
import { TIME_AWARDS, pct } from '../viz/rhythm/rhythm';
import {
  AWARD_LABELS,
  CHAPTER_COLORS,
  CHRONOTYPE_LABELS,
  PLATFORM_LABELS,
  formatLatency,
  formatMinutes,
  hourLabel,
  yoy,
  type ChapterKey,
} from './format';

interface ChapterReportProps {
  report: PersonalReportData;
  onSwitchUser: () => void;
}

interface Chapter {
  key: ChapterKey;
  title: string;
  statement: React.ReactNode;
  body: React.ReactNode;
  note?: string;
}

const MUTED = '#9A978F';

const REPORT_GRID: WeekHourTheme = {
  cell: level => (level === 0 ? '#1E1E22' : `rgba(242,193,78,${[0, 0.2, 0.38, 0.58, 0.8, 1][level]})`),
  bar: CHAPTER_COLORS.rhythm,
  radius: 1,
  label: 'text-[#9A978F]',
  weekendLabel: 'text-[#ECEAE4]',
  ring: 'ring-[#ECEAE4]',
};

const REPORT_SCATTER: RhythmScatterTheme = {
  dot: '#5A574F',
  line: '#33333A',
  label: 'text-[#9A978F]',
  weekendText: 'text-[#C9C6BE]',
  weekdayText: 'text-[#C9C6BE]',
  highlight: CHAPTER_COLORS.rhythm,
};

/** "多于 X% 的群友" with the 100% case turned into "全群最多". */
const vs = (p: number, more: string, top: string) => (p >= 100 ? top : `${more.replace('{p}', String(p))}`);
const n = (v: number) => v.toLocaleString();

const ChapterReport: React.FC<ChapterReportProps> = ({ report: r, onSwitchUser }) => {
  const sectionRefs = useRef<(HTMLElement | null)[]>([]);
  const cardRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(-1);
  const [saving, setSaving] = useState(false);

  const chapters = buildChapters(r, cardRef);

  // Scroll spy: the chapter crossing 40% of the viewport is the current one.
  useEffect(() => {
    const els = sectionRefs.current.filter((el): el is HTMLElement => !!el);
    if (!els.length) return;
    const observer = new IntersectionObserver(
      entries => {
        entries.forEach(e => {
          const i = els.indexOf(e.target as HTMLElement);
          if (e.isIntersecting) setActive(i);
          // Scrolled back above the first chapter: the title page again
          else if (i === 0 && e.boundingClientRect.top > 0) setActive(-1);
        });
      },
      { rootMargin: '-40% 0px -59% 0px' },
    );
    els.forEach(el => observer.observe(el));
    return () => observer.disconnect();
  }, [chapters.length]);

  // Phone nav: hide while scrolling down, show again on any scroll up (or near the top).
  const [navHidden, setNavHidden] = useState(false);
  useEffect(() => {
    let lastY = window.scrollY;
    const onScroll = () => {
      const y = window.scrollY;
      if (y < 56) setNavHidden(false);
      else if (y > lastY + 4) setNavHidden(true);
      else if (y < lastY - 4) setNavHidden(false);
      if (Math.abs(y - lastY) > 4) lastY = y;
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const goTo = (i: number) => sectionRefs.current[i]?.scrollIntoView({ behavior: 'smooth', block: 'start' });

  const saveCard = async () => {
    if (!cardRef.current || saving) return;
    setSaving(true);
    try {
      const canvas = await html2canvas(cardRef.current, { backgroundColor: '#0F0F11', scale: 2, useCORS: true });
      const link = document.createElement('a');
      link.download = `${r.year}-annual-report-${r.nickname}.png`;
      link.href = canvas.toDataURL('image/png');
      link.click();
    } catch (err) {
      console.error('Failed to save image:', err);
      alert('保存图片失败，请尝试手动截图');
    } finally {
      setSaving(false);
    }
  };

  const current = active >= 0 ? chapters[active] : null;

  return (
    <div className="min-h-screen bg-[#0F0F11] text-[#ECEAE4]">
      {/* Phone: the site nav and a chapter bar stay on top together. Scrolling down slides
          the nav out (leaving the chapter bar); scrolling up brings it back. Desktop: the nav stays put. */}
      <div
        className={cn(
          'sticky top-0 z-30 transition-transform duration-300',
          navHidden && 'max-lg:-translate-y-14',
        )}
      >
        <SiteNav />

        <div className="border-b border-[#26262A] bg-[#0F0F11] px-5 pt-2.5 pb-3 lg:hidden">
        <div className="flex h-9 items-center justify-between">
          <span className="flex min-w-0 items-center gap-2">
            <UserAvatar userId={r.uid} nickname={r.nickname} size={40} avatarDataUrl={r.user.avatar_data_url} className="h-7 w-7 shrink-0 text-xs" />
            <span className="truncate text-sm font-bold">{r.nickname}</span>
          </span>
          <button onClick={onSwitchUser} className="flex items-center gap-1 py-2 pl-3 text-[13px] text-[#9A978F]">
            <LogOut size={14} aria-hidden="true" />退出
          </button>
        </div>
        <div className="mt-1.5 flex gap-1">
          {chapters.map((c, i) => (
            <button
              key={c.key}
              onClick={() => goTo(i)}
              aria-label={`跳到第${i + 1}章：${c.title}`}
              className="h-3 flex-1 py-1"
            >
              <span className="block h-[3px]" style={{ background: i <= active ? CHAPTER_COLORS[c.key] : '#26262A' }} />
            </button>
          ))}
        </div>
        <div className="mt-1 text-[11px] text-[#9A978F]">
          {current ? `${String(active + 1).padStart(2, '0')} / ${String(chapters.length).padStart(2, '0')}　${current.title}` : '扉页'}
        </div>
      </div>
      </div>

      <div className="mx-auto flex max-w-[1240px] gap-14 px-5 pb-14 lg:px-10 lg:pt-9">
        {/* Desktop: table of contents */}
        <aside className="sticky top-[92px] hidden w-[240px] shrink-0 self-start lg:block">
          <div className="mb-1.5 flex items-center gap-3">
            <UserAvatar userId={r.uid} nickname={r.nickname} size={100} avatarDataUrl={r.user.avatar_data_url} className="h-12 w-12 text-xl" />
            <div className="min-w-0">
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-xl font-black">{r.nickname}</span>
                <button onClick={onSwitchUser} className="flex shrink-0 items-center gap-1 text-xs text-[#9A978F] hover:text-[#ECEAE4]">
                  <LogOut size={13} aria-hidden="true" />退出
                </button>
              </div>
              <div className="text-xs text-[#9A978F]">{r.year}年，第{r.rank}名（共{r.totalUsers}人）</div>
            </div>
          </div>
          <nav className="mt-7 flex flex-col" aria-label="章节">
            {chapters.map((c, i) => (
              <button
                key={c.key}
                onClick={() => goTo(i)}
                aria-current={i === active ? 'true' : undefined}
                className="flex min-h-11 items-center gap-3 border-l-[3px] pl-3 text-left transition-colors"
                style={{ borderColor: i === active ? CHAPTER_COLORS[c.key] : '#26262A', color: i === active ? '#ECEAE4' : MUTED }}
              >
                <span className="text-xs">{String(i + 1).padStart(2, '0')}</span>
                <span className="text-[15px]">{c.title}</span>
              </button>
            ))}
          </nav>
          <div className="mt-6 flex flex-col gap-2">
            <button onClick={saveCard} className="h-10 rounded-lg border border-[#3A3A40] text-sm hover:bg-[#1A1A1E]">
              {saving ? '保存中…' : '保存总结卡片'}
            </button>
          </div>
        </aside>

        <main className="min-w-0 flex-1">
          {/* Title page */}
          <section className="flex flex-col gap-6 pt-6 pb-10 lg:flex-row lg:items-center lg:gap-8 lg:pt-2 lg:pb-11">
            <Illustration src={r.illustrations.hero} color="#ECEAE4" className="aspect-4/3 w-full lg:order-2 lg:w-[46%]" />
            <div className="min-w-0 flex-1">
              <div className="text-xs text-[#9A978F] lg:text-[13px]">{r.year}年，{r.nickname}的一年</div>
              <h1 className="mt-3 mb-3.5 text-[34px] leading-tight font-black lg:mt-3.5 lg:mb-4 lg:text-[52px]">
                {r.peakHour !== null ? (
                  <>
                    <Hl color={CHAPTER_COLORS.rhythm}>{hourLabel(r.peakHour)}</Hl>，<br />
                    {r.nickname}上线了。
                  </>
                ) : (
                  <>{r.nickname}的{r.year}</>
                )}
              </h1>
              <p className="text-[15px] leading-relaxed text-[#C9C6BE] lg:text-base">
                这一年你在群里说了{n(r.user.message_count)}句话。往下翻，是这一年的{chapters.length}个章节。
              </p>
            </div>
          </section>

          {chapters.map((c, i) => (
            <ChapterSection
              key={c.key}
              ref={el => { sectionRefs.current[i] = el; }}
              id={`ch-${c.key}`}
              number={i + 1}
              title={c.title}
              color={CHAPTER_COLORS[c.key]}
              illustration={r.illustrations.chapters?.[c.key]}
              statement={c.statement}
            >
              {c.body}
              {c.note && <p className="mt-5 text-xs text-[#9A978F]">{c.note}</p>}
            </ChapterSection>
          ))}

          <div className="flex gap-3 lg:hidden">
            <button onClick={saveCard} className="h-12 flex-1 rounded-lg bg-[#ECEAE4] font-bold text-[#0F0F11]">
              {saving ? '保存中…' : '保存总结卡片'}
            </button>
          </div>
        </main>
      </div>
    </div>
  );
};

function buildChapters(r: PersonalReportData, cardRef: React.RefObject<HTMLDivElement | null>): Chapter[] {
  const chapters: Chapter[] = [];

  // 01 attendance
  {
    const c = CHAPTER_COLORS.attendance;
    chapters.push({
      key: 'attendance',
      title: '在场证明',
      statement: (
        <>
          这一年你说了<Hl color={c}>{n(r.user.message_count)}</Hl>句话，排全群第<Hl color={c}>{r.rank}</Hl>。
          {r.activeDays !== null && (
            <>
              <Hl color={c}>{r.activeDays}</Hl>天里都有你
              {r.longestStreak ? <>，最长一口气连续出勤<Hl color={c}>{r.longestStreak}</Hl>天</> : null}。
            </>
          )}
        </>
      ),
      body: (
        <div className="grid grid-cols-3 gap-x-4 gap-y-5 sm:grid-cols-5 sm:gap-7 lg:w-fit">
          {r.beatsByMessages > 0 && <Fig value={`${r.beatsByMessages}%`} caption="超过的群友" />}
          <Fig value={n(r.repliesReceived)} caption="被回复" />
          <Fig value={r.featured} caption="精华" />
          <Fig value={r.repeats} caption="复读" />
          <Fig value={r.withdrawn} caption="撤回" />
        </div>
      ),
    });
  }

  // 02 rhythm
  if (r.hours || r.style.length || r.rhythm) {
    const c = CHAPTER_COLORS.rhythm;
    const rh = r.rhythm;
    const topAward = rh?.awards[0];
    const who = topAward
      ? topAward.rank === 1
        ? `全群头号${TIME_AWARDS[topAward.key].title}`
        : `全群第${topAward.rank}的${TIME_AWARDS[topAward.key].title}`
      : rh?.quadrant
        ? rh.quadrant.label
        : r.chronotype
          ? CHRONOTYPE_LABELS[r.chronotype]
          : null;
    const clauses: React.ReactNode[] = [];
    if (r.peakHour !== null) clauses.push(<>最常在<Hl color={c}>{hourLabel(r.peakHour)}</Hl>出现</>);
    if (rh && rh.lateNights > 0) {
      clauses.push(<><Hl color={c}>{rh.lateNights}</Hl>个夜晚聊过零点，{vs(rh.lateBeats, '比{p}%的群友多', '全群最多')}</>);
    } else if (rh) {
      clauses.push(<>一天的第一句通常在<Hl color={c}>{rh.first}</Hl>，最后一句在<Hl color={c}>{rh.last}</Hl></>);
    } else if (r.nightRatio !== null && r.nightBeats !== null) {
      clauses.push(<>夜间发言占<Hl color={c}>{Math.round(r.nightRatio * 100)}%</Hl>，比<Hl color={c}>{r.nightBeats}%</Hl>的群友更晚</>);
    }
    if (r.latencySeconds !== null && r.latencyBeats !== null) {
      clauses.push(<>回话的中位数是<Hl color={c}>{formatLatency(r.latencySeconds)}</Hl>，比{r.latencyBeats}%的人快</>);
    }
    chapters.push({
      key: 'rhythm',
      title: '时差',
      statement: clauses.length ? (
        <>
          {who && <>你是{who}：</>}
          {clauses.map((cl, i) => <React.Fragment key={i}>{i > 0 && (i === clauses.length - 1 && i > 1 ? '；' : '，')}{cl}</React.Fragment>)}。
        </>
      ) : (
        <>{who ? `你是${who}。` : '你的节奏。'}</>
      ),
      body: (
        <div className="flex flex-col gap-9">
          {rh ? (
            <div>
              <div className="mb-3 text-xs text-[#9A978F]">你的一周 × 24小时</div>
              <WeekHourGrid grid={rh.grid} weekdayNames={rh.weekdayNames} weekdayDays={rh.weekdayDays} theme={REPORT_GRID} />
            </div>
          ) : (
            r.hours && <HourBars hours={r.hours} peak={r.peakHour} color={c} />
          )}

          {rh && (
            <div className="flex flex-col gap-8 lg:flex-row lg:gap-10">
              <div className="lg:flex-1">
                <div className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-3 lg:grid-cols-2">
                  <Fig small value={rh.first} caption="一天的第一句" />
                  <Fig small value={rh.last} caption="一天的最后一句" />
                  <Fig small value={`${rh.lateNights}夜`} caption={`聊过零点，${vs(rh.lateBeats, '多于{p}%的群友', '全群最多')}`} />
                  <Fig small value={`${rh.earlyMornings}早`} caption={`9点前开聊，${vs(rh.earlyBeats, '多于{p}%的群友', '全群最多')}`} />
                  {rh.weekendRatio != null && rh.weekendBeats != null && (
                    <Fig
                      small
                      value={`${rh.weekendRatio.toFixed(2)}×`}
                      caption={`周末 ÷ 工作日，${vs(rh.weekendBeats, '比{p}%的群友更爱周末', '全群最爱周末')}`}
                    />
                  )}
                  <Fig small value={pct(rh.workShare)} caption={`发在上班时间，${vs(rh.workBeats, '高于{p}%的群友', '全群最高')}`} />
                </div>
                <p className="mt-5 text-sm text-[#C9C6BE]">
                  {pct(rh.focus.share)}的话集中在<span className="tabular-nums" style={{ color: c }}>{rh.focus.start}–{(rh.focus.start + 3) % 24}点</span>
                  {rh.center && <>，平均下来你的「群聊时刻」是<span className="tabular-nums" style={{ color: c }}>{rh.center}</span></>}。
                </p>
                {rh.awards.length > 0 && (
                  <div className="mt-4 flex flex-wrap gap-2">
                    {rh.awards.map(a => (
                      <span key={a.key} className="border px-2.5 py-1 text-[13px]" style={{ borderColor: c, color: c }} title={a.value}>
                        {TIME_AWARDS[a.key].title}，第{a.rank}名
                      </span>
                    ))}
                  </div>
                )}
              </div>
              {rh.me && rh.groupCenter != null && rh.points.length > 0 && (
                <div className="lg:flex-[1.2]">
                  <div className="mb-3 text-xs text-[#9A978F]">你在群友作息坐标里的位置</div>
                  <RhythmScatter points={rh.points} groupCenter={rh.groupCenter} dayStart={rh.dayStart} theme={REPORT_SCATTER} me={{ ...rh.me, uid: r.uid, nickname: r.nickname, avatar: r.user.avatar_data_url }} />
                </div>
              )}
            </div>
          )}

          {r.style.length > 0 && (
            <div>
              <div className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4 lg:w-fit lg:gap-x-10">
                {r.style.map(m => (
                  <Fig key={m.key} small value={m.value} caption={m.note ? `${m.label}，${m.note}` : m.label} />
                ))}
              </div>
              {r.styleLabel && (
                <p className="mt-5 text-sm text-[#C9C6BE]">
                  聊天风格：<span className="font-bold" style={{ color: c }}>{r.styleLabel}</span>
                </p>
              )}
            </div>
          )}
        </div>
      ),
    });
  }

  // 03 topics
  if (r.topicCount > 0 || r.topics.length) {
    const c = CHAPTER_COLORS.topics;
    const maxWord = Math.max(...r.words.map(w => w.count), 1);
    chapters.push({
      key: 'topics',
      title: '名场面',
      statement: (
        <>
          参与了<Hl color={c}>{r.topicCount}</Hl>个话题
          {r.firestarter ? <>，亲手发起<Hl color={c}>{r.firestarter}</Hl>个</> : null}
          {r.revived ? <>，还让<Hl color={c}>{r.revived}</Hl>个冷掉的话题重新热起来</> : null}。
        </>
      ),
      body: (
        <div className="flex flex-col gap-8 lg:flex-row lg:gap-10">
          {r.topics.length > 0 && (
            <div className="min-w-0 lg:flex-[1.3]">
              <ol>
                {r.topics.map((t, i) => (
                  <li key={t.topicId} className="grid grid-cols-[24px_minmax(0,1fr)_auto] items-baseline gap-3 border-b border-[#26262A] py-2.5">
                    <span className="text-xs text-[#9A978F]">{String(i + 1).padStart(2, '0')}</span>
                    <span className="truncate text-[15px] lg:text-base" title={t.title}>{t.title}</span>
                    <span className="text-xs text-[#9A978F]">
                      {t.month ? `${t.month}月，` : ''}{t.mine !== null ? `你${t.mine} / ${t.total}` : `${t.total}条`}
                    </span>
                  </li>
                ))}
              </ol>
              {r.loyalty && (
                <p className="mt-3 text-xs text-[#9A978F]">
                  {r.loyalty.label}，{Math.round(r.loyalty.dominantRatio * 100)}%的发言落在最投入的那个话题
                </p>
              )}
            </div>
          )}
          {r.words.length > 0 && (
            <div className="lg:flex-1">
              <p className="leading-normal">
                {r.words.map((w, i) => (
                  <span
                    key={w.term}
                    title={`${w.count}次`}
                    className="mr-2 inline-block"
                    style={{
                      fontSize: `${14 + Math.round(20 * Math.sqrt(w.count / maxWord))}px`,
                      fontWeight: i < 3 ? 800 : 500,
                      color: i < 3 ? '#ECEAE4' : i < 6 ? c : MUTED,
                    }}
                  >
                    {w.term}
                  </span>
                ))}
              </p>
              <div className="mt-2 text-xs text-[#9A978F]">年度高频词</div>
            </div>
          )}
        </div>
      ),
    });
  }

  // 04 people
  if (r.friends.length || r.quotes.length || r.connections?.count) {
    const c = CHAPTER_COLORS.people;
    const best = r.friends[0];
    const maxShared = best?.shared || 1;
    chapters.push({
      key: 'people',
      title: '同框',
      statement: best ? (
        <>
          和你同框最多的是<Hl color={c}>{best.nickname}</Hl>：<Hl color={c}>{best.shared}</Hl>个话题里都有你们俩，重合度{Math.round(best.overlap * 100)}%。
        </>
      ) : (
        <>这一年你更习惯独来独往{r.quotes.length ? '，但说过的话有人记得' : ''}。</>
      ),
      body: (
        <div className="flex flex-col gap-8 lg:flex-row lg:gap-10">
          {(r.friends.length > 0 || r.connections) && (
            <div className="flex flex-col gap-3 lg:flex-1">
              {r.friends.map(f => (
                <div key={f.uid} className="flex items-center gap-3">
                  <UserAvatar userId={f.uid} nickname={f.nickname} size={40} avatarDataUrl={f.avatar} className="h-8 w-8 shrink-0 text-sm lg:h-9 lg:w-9" />
                  <span className="w-20 truncate text-sm">{f.nickname}</span>
                  <div className="h-1.5 flex-1 bg-[#1E1E22]">
                    <div className="h-1.5" style={{ width: `${(f.shared / maxShared) * 100}%`, background: c }} />
                  </div>
                  <span className="w-7 text-right text-xs text-[#9A978F]">{f.shared}</span>
                </div>
              ))}
              {r.connections && r.connections.count > 0 && (
                <p className="mt-2 text-sm text-[#C9C6BE]">
                  这一年你和<span className="font-semibold" style={{ color: c }}>{r.connections.count}</span>位群友有过直接互动
                  {r.connections.beats > 0 && <span className="text-[#9A978F]">，多于{r.connections.beats}%的人</span>}。
                </p>
              )}
            </div>
          )}
          {r.quotes.length > 0 && (
            <div className="lg:flex-[1.3]">
              <div className="mb-2.5 text-xs text-[#9A978F]">你被引用最多的话</div>
              <blockquote className="text-lg leading-normal font-bold lg:text-[22px]">
                “{r.quotes[0].text}”<span className="text-[13px] font-normal" style={{ color: c }}> ×{r.quotes[0].refs}</span>
              </blockquote>
              {r.quotes.slice(1).map((q, i) => (
                <div key={i} className="mt-2 text-[15px] leading-normal text-[#C9C6BE]">
                  “{q.text}” <span className="text-xs text-[#9A978F]">×{q.refs}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      ),
    });
  }

  // 05 media
  const m = r.media;
  const prev = m?.voice.previous;
  if (m && (m.voice.count || m.image.count || m.share.count || m.file.count || prev?.count)) {
    const c = CHAPTER_COLORS.media;
    const voiceChange = prev ? yoy(m.voice.count, prev.count) : null;
    const platforms = Object.entries(m.share.platform_counts || {}).sort((a, b) => b[1] - a[1]);
    const shades = [c, '#8D6AA3', '#5E4A6B', '#3A3140'];
    const parts: React.ReactNode[] = [];
    if (m.voice.count) {
      parts.push(
        <React.Fragment key="v">
          发了<Hl color={c}>{m.voice.count}</Hl>条语音
          {voiceChange && <>，比去年同期{voiceChange.startsWith('-') ? '少' : '多'} <Hl color={c}>{voiceChange.replace(/^[+-]/, '')}</Hl></>}
        </React.Fragment>,
      );
    }
    if (m.share.count) {
      parts.push(
        <React.Fragment key="s">
          分享{m.share.count}次
          {platforms[0] && <>，其中<Hl color={c}>{platforms[0][1]}</Hl>次来自{PLATFORM_LABELS[platforms[0][0]] || platforms[0][0]}</>}
        </React.Fragment>,
      );
    }
    if (m.image.count) parts.push(<React.Fragment key="i">发了<Hl color={c}>{m.image.count}</Hl>张图</React.Fragment>);

    const hasVoice = m.voice.count > 0 || (prev?.count ?? 0) > 0;
    const chars = m.voice.char_count ?? 0;
    const prevLine = (before: number | undefined, fmt: (v: number) => string, now: number) => {
      if (!prev || before === undefined) return null;
      if (before === 0) return now > 0 ? '去年同期没有' : null;
      const change = yoy(now, before);
      return `去年同期${fmt(before)}${change && change !== '+0%' ? `，${change}` : ''}`;
    };
    const voiceFigs = [
      { label: '语音时长', value: formatMinutes(m.voice.total_duration), prev: prevLine(prev?.total_duration, formatMinutes, m.voice.total_duration) },
      { label: '转写字数', value: n(chars), prev: prevLine(prev?.char_count, v => `${n(v)}字`, chars) },
      { label: '最长一条', value: `${m.voice.max_duration}秒`, prev: null },
    ];

    chapters.push({
      key: 'media',
      title: '外链与回声',
      statement: parts.length ? (
        <>你{parts.map((p, i) => <React.Fragment key={i}>{i > 0 && '；'}{p}</React.Fragment>)}。</>
      ) : (
        <>今年你没怎么发语音和链接，去年同期发过{prev?.count}条语音。</>
      ),
      body: (
        <div className="flex flex-col gap-7 lg:flex-row lg:items-start lg:gap-10">
          <div className="grid grid-cols-3 gap-x-4 gap-y-5 lg:flex-[1.3]">
            {hasVoice &&
              voiceFigs.map(f => (
                <Fig key={f.label} small value={f.value} caption={f.prev ? <>{f.label}<br />{f.prev}</> : f.label} />
              ))}
            <Fig small value={n(m.image.count)} caption="图片" />
            {m.file.count > 0 && <Fig small value={m.file.count} caption={`文件，${(m.file.total_size / 1024 / 1024).toFixed(1)} MB`} />}
          </div>
          <div className="lg:flex-1">
            {platforms.length > 0 && (
              <>
                <div className="flex h-2.5 gap-0.5">
                  {platforms.map(([p, count], i) => (
                    <div key={p} style={{ flex: count, background: shades[Math.min(i, shades.length - 1)] }} />
                  ))}
                </div>
                <div className="mt-2 text-xs text-[#9A978F]">
                  {platforms.map(([p, count]) => `${PLATFORM_LABELS[p] || p} ${count}`).join('、')}
                </div>
              </>
            )}
            {m.awards.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-2">
                {m.awards.map(a => (
                  <span key={a} className="border px-2.5 py-1 text-[13px]" style={{ borderColor: c, color: c }}>
                    {AWARD_LABELS[a] || a}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      ),
    });
  }

  // 06 summary
  {
    const s = r.summary;
    chapters.push({
      key: 'summary',
      title: '判词',
      statement: s?.one_liner ? <>{s.one_liner}</> : <>这一年，有点意思。</>,
      body: (
        <div className="flex flex-col gap-7 lg:flex-row lg:gap-8">
          <div ref={cardRef} className="rounded bg-[#ECEAE4] p-5 text-[#0F0F11] lg:flex-[3] lg:px-7.5 lg:py-7">
            {r.illustrations.hero && (
              <img src={r.illustrations.hero} alt="" aria-hidden="true" className="mb-4 aspect-[3/1] w-full object-cover" />
            )}
            <div className="text-xs text-[#55534D]">
              {r.nickname}，{r.year}，{n(r.user.message_count)}条，{r.topicCount}个话题
            </div>
            {s ? (
              <>
                <p className="mt-3 mb-3.5 text-[15px] leading-loose whitespace-pre-wrap">{s.summary_markdown}</p>
                {s.keywords?.length > 0 && (
                  <div className="text-xs text-[#55534D]">{s.keywords.map(k => `#${k}`).join(' ')}</div>
                )}
              </>
            ) : (
              <p className="mt-3 text-[15px] text-[#55534D]">年度总结生成中，稍后再来看看。</p>
            )}
            <div className="mt-4 border-t border-[#C9C5BB] pt-3 text-[11px] text-[#55534D]">以上文字由大模型生成，不代表任何人类观点，仅供娱乐</div>
          </div>
          {r.badges && (
            <div className="lg:flex-[2]">
              <div className="mb-2.5 text-xs text-[#9A978F]">成就{r.badges.filter(b => b.unlocked).length} / {r.badges.length}</div>
              <div className="flex flex-wrap gap-2">
                {r.badges.map(b => (
                  <span
                    key={b.text}
                    className={b.unlocked ? 'border border-[#ECEAE4] px-2.5 py-1.5 text-[13px]' : 'border border-[#2E2E33] px-2.5 py-1.5 text-[13px] text-[#8A877F] line-through'}
                  >
                    {b.text}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      ),
    });
  }

  return chapters;
}

export default ChapterReport;
