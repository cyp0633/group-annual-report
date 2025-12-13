import React from 'react';
import { motion } from 'framer-motion';
import type { Topic, UserMap } from '../types/data';
import { cn } from '../utils/cn';

interface TimelineItemProps {
  topic: Topic;
  users: UserMap;
  index: number;
  onClick?: (topic: Topic) => void;
  compact?: boolean;
}

const TimelineItem: React.FC<TimelineItemProps> = ({ topic, users, index, onClick, compact = false }) => {
  return (
    <motion.div
      initial={{ opacity: 0, x: -20 }}
      whileInView={{ opacity: 1, x: 0 }}
      viewport={{ once: true, margin: "-50px" }}
      transition={{ duration: 0.4, delay: index % 5 * 0.1 }}
      className={cn("relative", compact ? "pl-2" : "pl-8 md:pl-0")}
    >
      <div 
        onClick={() => onClick && onClick(topic)}
        className={cn(
        "group relative border rounded-2xl backdrop-blur-sm transition-colors duration-300 cursor-pointer",
        compact 
          ? "bg-transparent border-transparent hover:bg-white/5 p-3" // Compact Mode
          : "bg-white/5 border-white/10 p-6 hover:bg-white/10 hover:shadow-[0_0_30px_rgba(34,211,238,0.1)] hover:border-cyan-500/30", // Normal Mode
        "active:scale-[0.99] transition-transform"
      )}>
        {/* Connector Line Dot (Only for major items) */}
        {!compact && (
           <div className="absolute left-[-41px] md:left-[-41px] top-8 w-4 h-4 rounded-full bg-slate-950 border-2 border-cyan-500 shadow-[0_0_10px_rgba(34,211,238,0.5)] z-10 group-hover:scale-125 transition-transform" />
        )}
        
        {/* Content */}
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-2">
               <span className={cn(
                 "text-xs font-mono px-2 py-1 rounded",
                 compact ? "text-gray-500 bg-transparent p-0" : "text-cyan-400 bg-cyan-950/30"
               )}>
                 {new Date(topic.start_ts).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}
               </span>
               {topic.category && !compact && (
                 <span className="text-xs font-bold text-purple-400 border border-purple-500/30 px-2 py-1 rounded-full uppercase tracking-wider">
                   {topic.category}
                 </span>
               )}
            </div>
            
            <h3 className={cn(
              "font-bold text-white group-hover:text-cyan-200 transition-colors",
              compact ? "text-base mb-1" : "text-xl md:text-2xl mb-3"
            )}>
              {topic.title}
            </h3>
            
            {!compact && (
              <p className="text-gray-300 leading-relaxed text-sm md:text-base mb-4">
                {topic.summary}
              </p>
            )}

            {/* Stats Footer */}
            <div className="flex items-center gap-4 text-xs text-gray-500 font-mono">
               <div className="flex items-center gap-1">
                 <span className="text-gray-300">{topic.message_count}</span> msgs
               </div>
               {/* Hide extra stats in compact mode */}
               {!compact && (
                 <>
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
                   </div>
                 </>
               )}
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
};

export default TimelineItem;

