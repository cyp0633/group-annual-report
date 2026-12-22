import React, { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import SiteNav from '../components/ui/SiteNav';
import { useData } from '../contexts/DataContext';
import { usePersonalReport } from '../hooks/usePersonalReport';
import ChapterReport from '../components/report/ChapterReport';

const PersonalReport: React.FC = () => {
  const { users, isLoading } = useData();
  const [searchParams, setSearchParams] = useSearchParams();
  const [query, setQuery] = useState('');
  const [notFound, setNotFound] = useState(false);

  const qq = searchParams.get('qq');
  const report = usePersonalReport(qq && users[qq] ? qq : null);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    // A QQ number, or else an exact nickname
    const uid = users[q] ? q : Object.keys(users).find(k => users[k].nickname === q);
    if (uid) {
      setNotFound(false);
      setSearchParams({ qq: uid });
      window.scrollTo(0, 0);
    } else {
      setNotFound(true);
    }
  };

  if (report) {
    return <ChapterReport key={report.uid} report={report} onSwitchUser={() => setSearchParams({})} />;
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#0F0F11] text-[#ECEAE4]">
      <SiteNav />
      <div className="flex flex-1 items-center justify-center px-5 pb-24">
        <form onSubmit={handleSearch} className="w-full max-w-sm">
          <div className="mb-3 text-[13px] tracking-widest text-[#9A978F]">个人年报</div>
          <h1 className="mb-2 text-3xl font-black">翻开你的这一年</h1>
          <p className="mb-7 text-sm text-[#9A978F]">输入QQ号或群昵称。只收录有发言的成员。</p>
          <label htmlFor="report-query" className="sr-only">QQ号或群昵称</label>
          <input
            id="report-query"
            type="text"
            autoComplete="off"
            placeholder="QQ号或群昵称"
            value={query}
            onChange={e => { setQuery(e.target.value); setNotFound(false); }}
            className="h-12 w-full rounded-lg border border-[#3A3A40] bg-[#16161A] px-4 text-lg placeholder:text-[#6E6B64] focus:border-[#ECEAE4] focus:outline-none"
          />
          <p className="mt-2 h-5 text-sm text-[#E4572E]" role="status">
            {notFound && '没有找到这位成员，换个写法试试？'}
            {!notFound && qq && !isLoading && !users[qq] && '链接里的成员不在名单上。'}
          </p>
          <button
            type="submit"
            disabled={isLoading}
            className="mt-2 h-12 w-full rounded-lg bg-[#ECEAE4] font-bold text-[#0F0F11] transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {isLoading ? '数据加载中…' : '生成报告'}
          </button>
        </form>
      </div>
    </div>
  );
};

export default PersonalReport;
