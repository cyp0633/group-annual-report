import React, { useEffect, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useData } from '../contexts/DataContext';
import SiteNav from '../components/ui/SiteNav';
import YearLanes from '../components/timeline/YearLanes';
import MonthNav from '../components/timeline/MonthNav';
import MonthSection from '../components/timeline/MonthSection';
import { DayPanel, SidePanel, StorylinePanel } from '../components/timeline/Panels';
import { indexTopics, total } from '../components/timeline/topics';

/**
 * The year in topics: the storylines as lanes, then month by month what else was going on.
 * ?s= opens a storyline and ?d= a day; ?i= points at one conversation, alone or in either;
 * ?m= is the month to start a storyline at.
 */
const Timeline: React.FC = () => {
  const { topics, topicsMissing, loadTopics, users, isLoading, monthlyWordcloud, loadMonthlyWordcloud, monthCovers, loadMonthCovers, replays, loadReplays } = useData();
  const [params, setParams] = useSearchParams();

  useEffect(() => {
    loadTopics();
    loadMonthlyWordcloud();
    loadMonthCovers();
    loadReplays();
    // The loaders are new functions on every render and run only once anyway.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const index = useMemo(() => (topics ? indexTopics(topics) : null), [topics]);
  const months = useMemo(() => {
    const seen = new Set(Object.keys(topics?.days ?? {}).map(d => d.slice(0, 7)));
    return index ? index.scale.months.map(m => m.key).filter(m => seen.has(m)) : [];
  }, [index, topics]);

  // The bubbles have to be there before a panel opens at some place in it
  if (!index || isLoading || !replays) {
    return (
      <div className="min-h-screen bg-[#0F0F11] text-[#9A978F]">
        <SiteNav className="sticky top-0 z-30" />
        <p className="px-5 py-20 text-center text-sm">{topicsMissing ? '还没有话题数据。' : '正在翻聊天记录…'}</p>
      </div>
    );
  }

  const { data, scale } = index;
  const focus = params.get('i');
  const focused = focus ? index.byId.get(focus) : undefined;
  const wanted = params.get('s');
  // A link to a conversation alone opens its storyline, or its day when it has none.
  const storyline = data.storylines.find(s => s.id === wanted) ?? (focused && !params.get('d') ? index.storylineOf.get(focused.id) : undefined);
  const day = storyline ? null : params.get('d') ?? focused?.day ?? null;

  const open = (next: Record<string, string | undefined>) =>
    setParams(Object.fromEntries(Object.entries(next).filter((e): e is [string, string] => !!e[1])), { preventScrollReset: true });
  const openStoryline = (s: string, i?: string) => open({ s, i });
  const openStorylineAt = (s: string, m: string) => open({ s, m });
  const openDay = (d: string, i?: string) => open({ d, i });
  const close = () => open({});

  let panel: React.ReactElement | null = null;
  if (storyline) {
    panel = <StorylinePanel key={storyline.id} storyline={storyline} index={index} users={users} replays={replays} focus={focus} month={params.get('m')} onClose={close} />;
  } else if (day) {
    panel = <DayPanel day={day} index={index} users={users} replays={replays} focus={focus} onDay={openDay} onStoryline={openStoryline} onClose={close} />;
  }

  const maxDay = Math.max(...Object.values(data.days).map(total), 1);

  return (
    <div className="min-h-screen bg-[#0F0F11] text-[#ECEAE4]">
      <SiteNav className="sticky top-0 z-30 bg-[#0F0F11]" />
      <main className="mx-auto max-w-[1320px] px-4 pb-20 lg:px-10">
        <header className="pt-8 pb-7 lg:pt-12 lg:pb-9">
          <h1 className="text-[34px] leading-tight font-black lg:text-[48px]">话题时间线</h1>
        </header>

        <YearLanes index={index} users={users} covered={!!panel} onStoryline={openStoryline} onDay={openDay} />

        <div className="mt-20 lg:grid lg:grid-cols-[248px_minmax(0,1fr)] lg:gap-4">
          <div><MonthNav months={months} /></div>
          <div className="min-w-0">
            {scale.months.map(m => (
            <MonthSection
              key={m.key} month={m.key} index={index} users={users} words={monthlyWordcloud?.[m.key] ?? []}
              cover={monthCovers?.[m.key]}
              maxDay={maxDay} onDay={openDay} onStoryline={openStorylineAt}
            />
          ))}
          </div>
        </div>
      </main>

      <SidePanel panel={panel} onClose={close} />
    </div>
  );
};

export default Timeline;
