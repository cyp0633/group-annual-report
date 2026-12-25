import React from 'react';
import SiteNav from '../components/ui/SiteNav';
import { useData } from '../contexts/DataContext';
import { usePersonalReport } from '../hooks/usePersonalReport';
import ChapterReport from '../components/report/ChapterReport';
import type { ReportPayload } from '../types/data';

const PersonalReport: React.FC<{ own: ReportPayload; onLogout: () => void }> = ({ own, onLogout }) => {
  const { isLoading } = useData();
  const report = usePersonalReport(own);

  if (report && !isLoading) return <ChapterReport key={report.uid} report={report} onLogout={onLogout} />;

  return (
    <div className="flex min-h-screen flex-col bg-[#0F0F11] text-[#ECEAE4]">
      <SiteNav />
      <div className="flex flex-1 items-center justify-center px-5 pb-24">
        <p className="text-sm text-[#9A978F]" role="status">加载中…</p>
      </div>
    </div>
  );
};

export default PersonalReport;
