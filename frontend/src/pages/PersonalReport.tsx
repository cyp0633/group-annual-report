import React, { useState } from 'react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';

const PersonalReport: React.FC = () => {
  const { users } = useData();
  const [qq, setQq] = useState('');
  const [report, setReport] = useState<any>(null);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (users[qq]) {
      setReport(users[qq]);
    } else {
      alert('未找到该用户数据，请确认QQ号（仅收录活跃用户）');
    }
  };

  return (
    <div className="min-h-screen bg-black text-white flex flex-col relative overflow-hidden">
      <Link to="/" className="absolute top-6 left-6 text-gray-400 hover:text-white transition-colors z-20">← 返回首页</Link>
      
      <div className="flex-1 flex flex-col items-center justify-center p-4 relative z-10">
        {!report ? (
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
        ) : (
          <div className="max-w-2xl w-full bg-gradient-to-b from-slate-900 to-black border border-white/10 p-8 rounded-3xl shadow-2xl relative overflow-hidden">
             {/* Decor */}
             <div className="absolute -top-20 -right-20 w-60 h-60 bg-purple-500/20 rounded-full blur-3xl"></div>
             <div className="absolute -bottom-20 -left-20 w-60 h-60 bg-cyan-500/20 rounded-full blur-3xl"></div>

             <div className="relative z-10 text-center">
                <div className="w-24 h-24 mx-auto bg-gray-700 rounded-full mb-6 border-4 border-black shadow-xl flex items-center justify-center text-2xl font-bold">
                   {report.nickname ? report.nickname[0] : qq[0]}
                </div>
                
                <h2 className="text-3xl font-bold mb-1">{report.nickname || qq}</h2>
                {report.award && (
                   <div className="inline-block bg-gradient-to-r from-yellow-400 to-orange-500 text-black font-black px-4 py-1 rounded-full text-sm mb-8 transform -rotate-1">
                     {report.award.title}
                   </div>
                )}

                <div className="grid grid-cols-2 gap-4 mb-8">
                  <div className="bg-white/5 p-4 rounded-2xl">
                    <div className="text-3xl font-black text-cyan-400">{report.message_count}</div>
                    <div className="text-xs text-gray-500 uppercase tracking-wider">Total Messages</div>
                  </div>
                  <div className="bg-white/5 p-4 rounded-2xl">
                    <div className="text-3xl font-black text-purple-400">{report.topic_participation_count}</div>
                    <div className="text-xs text-gray-500 uppercase tracking-wider">Topics Joined</div>
                  </div>
                </div>

                {report.award && (
                  <div className="bg-white/5 p-6 rounded-2xl text-left mb-8 border-l-4 border-yellow-500">
                    <p className="text-gray-300 italic">"{report.award.comment}"</p>
                  </div>
                )}

                <button onClick={() => setReport(null)} className="text-gray-500 hover:text-white text-sm">
                  查询其他号码
                </button>
             </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default PersonalReport;
