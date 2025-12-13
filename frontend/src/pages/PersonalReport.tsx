import React, { useState, useEffect } from 'react';
import { useData } from '../contexts/DataContext';
import { Link, useSearchParams } from 'react-router-dom';
import StoryMode from '../components/StoryMode';

const PersonalReport: React.FC = () => {
  const { users, timeline, isLoading } = useData();
  const [qq, setQq] = useState('');
  const [reportUser, setReportUser] = useState<any>(null);
  const [searchParams, setSearchParams] = useSearchParams();

  useEffect(() => {
    if (!isLoading && users) {
      const qqParam = searchParams.get('qq');
      if (qqParam && users[qqParam]) {
        setReportUser(users[qqParam]);
        setQq(qqParam);
      }
    }
  }, [searchParams, users, isLoading]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (users[qq]) {
      setReportUser(users[qq]);
      setSearchParams({ qq });
    } else {
      alert('未找到该用户数据，请确认QQ号（仅收录活跃用户）');
    }
  };

  const handleClose = () => {
    setReportUser(null);
    setSearchParams({});
  };

  return (
    <div className="min-h-screen bg-black text-white flex flex-col relative overflow-hidden">
      {!reportUser && (
        <Link to="/" className="absolute top-6 left-6 text-gray-400 hover:text-white transition-colors z-20">← 返回首页</Link>
      )}
      
      {reportUser ? (
        <StoryMode 
          user={reportUser} 
          usersMap={users} 
          timeline={timeline} 
          onClose={handleClose} 
        />
      ) : (
        <div className="flex-1 flex flex-col items-center justify-center p-4 relative z-10">
          <div className="max-w-md w-full bg-white/5 border border-white/10 p-8 rounded-3xl backdrop-blur-lg">
            <h2 className="text-3xl font-bold mb-2 text-center">生成你的年度报告</h2>
            <p className="text-gray-400 mb-8 text-center text-sm">输入QQ号，解锁你的 2025 社交画像</p>
            
            <form onSubmit={handleSearch} className="space-y-4">
              <input 
                type="text" 
                placeholder="请输入 QQ 号" 
                value={qq}
                onChange={e => setQq(e.target.value)}
                className="w-full bg-black/50 border border-white/20 rounded-xl px-4 py-3 text-center text-xl focus:outline-none focus:border-cyan-500 transition-colors"
              />
              <button type="submit" className="w-full bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-bold py-3 rounded-xl hover:scale-[1.02] transition-transform">
                生成报告
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default PersonalReport;
