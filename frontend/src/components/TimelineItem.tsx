import React from 'react';
import { motion } from 'framer-motion';
import type { Topic, UserMap } from '../types/data';
import { cn } from '../utils/cn';

interface TimelineItemProps {
  topic: Topic;
  users: UserMap;
  index: number;
}

const TimelineItem: React.FC<TimelineItemProps> = ({ topic, users, index }) => {
  return (
    <motion.div
      initial={{ opacity: 0, x: -20 }}
      whileInView={{ opacity: 1, x: 0 }}
      viewport={{ once: true, margin: "-50px" }}
      transition={{ duration: 0.4, delay: index % 5 * 0.1 }}
      className="relative pl-8 md:pl-0"
    >
      <div className={cn(
        "group relative bg-white/5 border border-white/10 rounded-2xl p-6 backdrop-blur-sm hover:bg-white/10 transition-colors duration-300",
        "hover:shadow-[0_0_30px_rgba(34,211,238,0.1)] hover:border-cyan-500/30"
      )}>
        {/* Connector Line Dot */}
        <div className="absolute left-[-41px] md:left-[-41px] top-8 w-4 h-4 rounded-full bg-slate-950 border-2 border-cyan-500 shadow-[0_0_10px_rgba(34,211,238,0.5)] z-10 group-hover:scale-125 transition-transform" />
        
        {/* Content */}
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-2">
               <span className="text-xs font-mono text-cyan-400 bg-cyan-950/30 px-2 py-1 rounded">
                 {new Date(topic.start_ts).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}
               </span>
               {topic.category && (
                 <span className="text-xs font-bold text-purple-400 border border-purple-500/30 px-2 py-1 rounded-full uppercase tracking-wider">
                   {topic.category}
                 </span>
               )}
            </div>
            
            <h3 className="text-xl md:text-2xl font-bold text-white mb-3 group-hover:text-cyan-200 transition-colors">
              {topic.title}
            </h3>
            
            <p className="text-gray-300 leading-relaxed text-sm md:text-base mb-4">
              {topic.summary}
            </p>

            {/* Stats Footer */}
            <div className="flex items-center gap-4 text-xs text-gray-500 font-mono">
               <div className="flex items-center gap-1">
                 <span className="text-gray-300">{topic.message_count}</span> msgs
               </div>
               <div className="flex items-center gap-1">
                 <span className="text-gray-300">{topic.participant_count}</span> users
               </div>
               {/* Avatars preview */}
               <div className="flex -space-x-2 ml-auto">
                 {topic.participants && topic.participants.slice(0, 5).map(uid => (
                   <div key={uid} className="w-6 h-6 rounded-full bg-slate-700 border border-slate-900 flex items-center justify-center text-[10px] text-white overflow-hidden cursor-help" title={users[uid]?.nickname || uid.toString()}>
                     {(users[uid]?.nickname || String(uid))[0]}
                   </div>
                 ))}
                 {topic.participants && topic.participants.length > 5 && (
                   <div className="w-6 h-6 rounded-full bg-slate-800 border border-slate-900 flex items-center justify-center text-[10px] text-gray-400">
                     +{topic.participants.length - 5}
                   </div>
                 )}
               </div>
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default TimelineItem;

