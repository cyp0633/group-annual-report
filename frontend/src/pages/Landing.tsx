import React, { useEffect, useRef } from 'react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';
import TopicGalaxy from '../components/TopicGalaxy';
import { useInView, useMotionValue, useSpring } from 'framer-motion';

const AnimatedNumber = ({ value }: { value: number }) => {
  const ref = useRef<HTMLSpanElement>(null);
  const motionValue = useMotionValue(0);
  const springValue = useSpring(motionValue, { damping: 50, stiffness: 100 });
  const isInView = useInView(ref, { once: true, margin: "-100px" });

  useEffect(() => {
    if (isInView) {
      motionValue.set(value);
    }
  }, [isInView, value, motionValue]);

  useEffect(() => {
    springValue.on("change", (latest) => {
      if (ref.current) {
        ref.current.textContent = Math.round(latest).toLocaleString();
      }
    });
  }, [springValue]);

  return <span ref={ref}>0</span>;
};

const Landing: React.FC = () => {
  const { meta, timeline, isLoading } = useData();

  if (isLoading) return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center animate-pulse">Loading Universe...</div>;

  return (
    <div className="min-h-screen bg-black text-white flex flex-col items-center justify-center relative overflow-hidden">
      {/* Background decoration */}
      <div className="absolute top-0 left-0 w-full h-full bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-slate-900 via-black to-black -z-10"></div>
      
      {/* Galaxy Viz Background */}
      <div className="absolute inset-0 opacity-60">
        <TopicGalaxy topics={timeline} />
      </div>
      
      <div className="z-10 text-center max-w-4xl px-4 pointer-events-none"> {/* Disable pointer events to let clicks pass to chart */}
        <h1 className="text-6xl md:text-8xl font-black mb-6 tracking-tighter drop-shadow-2xl">
          <span className="bg-gradient-to-r from-cyan-400 via-blue-500 to-purple-600 bg-clip-text text-transparent">
            2025
          </span>
          <br />
          <span className="text-white">年度群聊报告</span>
        </h1>
        
        <p className="text-xl md:text-2xl text-gray-400 mb-12 font-light drop-shadow-md">
          穿越 <span className="font-mono text-cyan-300 font-bold"><AnimatedNumber value={meta?.total_messages || 0} /></span> 条消息的星河，<br/>
          重温 <span className="font-mono text-purple-300 font-bold"><AnimatedNumber value={meta?.total_topics || 0} /></span> 个难忘瞬间。
        </p>

        <div className="flex flex-col md:flex-row gap-6 justify-center items-center pointer-events-auto"> {/* Re-enable pointer events for buttons */}
          <Link to="/timeline" className="px-8 py-4 bg-white text-black rounded-full font-bold hover:scale-105 transition-transform shadow-[0_0_20px_rgba(255,255,255,0.3)] w-full md:w-auto">
            开启旅程
          </Link>
          <div className="flex gap-4 w-full md:w-auto justify-center">
            <Link to="/report" className="px-8 py-4 border border-white/20 text-white rounded-full hover:bg-white/10 transition-colors backdrop-blur-sm whitespace-nowrap">
              我的报告
            </Link>
            <button 
              onClick={() => document.dispatchEvent(new KeyboardEvent('keydown', {key: 'k', metaKey: true}))}
              className="px-4 py-4 border border-white/20 text-gray-400 rounded-full hover:text-white hover:bg-white/10 transition-colors backdrop-blur-sm"
              title="搜索 (Cmd+K)"
            >
              🔍
            </button>
          </div>
        </div>
        
        <div className="mt-8 text-xs text-gray-600 font-mono">
           Cmd/Ctrl + K 随时搜索
        </div>
      </div>
    </div>
  );
};

export default Landing;
