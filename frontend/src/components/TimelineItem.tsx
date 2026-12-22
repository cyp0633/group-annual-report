import React from 'react';
import { motion } from 'framer-motion';
import type { Topic, UserMap } from '../types/data';
import { cn } from '../utils/cn';
import UserAvatar from './ui/UserAvatar';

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
        "group relative border rounded-xl backdrop-blur-md transition-colors duration-300 cursor-pointer",
        compact 
          ? "bg-transparent border-transparent hover:bg-white/5 p-3" // Compact Mode
          : "bg-white/5 border-white/10 p-4 md:p-6 hover:bg-white/10 hover:border-white/20", // Normal Mode
        "active:scale-[0.99] transition-transform"
      )}>
        {/* Connector Line Dot (Only for major items) */}
        {!compact && (
           <div className="absolute -left-10.25 md:-left-10.25 top-7 w-4 h-4 rounded-full bg-black border-2 border-cyan-400 z-10 group-hover:bg-cyan-400 transition-colors" />
        )}
        
        {/* Content */}
        <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-2">
               <span className={cn(
                 "text-xs font-mono px-2 py-1 rounded",
                 compact ? "text-gray-500 bg-transparent p-0" : "text-cyan-300 bg-cyan-400/10"
               )}>
                 {new Date(topic.start_ts).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}
               </span>
               {topic.category && !compact && (
                 <span className="text-xs text-purple-300 bg-purple-400/10 border border-purple-400/30 px-2 py-0.5 rounded-full">
                   {topic.category}
                 </span>
               )}
            </div>
            
            <h3 className={cn(
              "font-bold text-white transition-colors",
              compact ? "text-base mb-1" : "text-xl md:text-2xl mb-3"
            )}>
              {topic.title}
            </h3>
            
            {!compact && (
              <p className="text-gray-400 leading-relaxed text-sm md:text-base mb-4">
                {topic.summary}
              </p>
            )}

            {/* Stats Footer */}
            <div className="flex items-center gap-4 text-xs text-gray-500">
               <div className="flex items-center gap-1">
                 <span className="font-mono font-bold text-gray-300">{topic.message_count}</span> 条消息
               </div>
               {/* Hide extra stats in compact mode */}
               {!compact && (
                 <>
                   <div className="flex items-center gap-1">
                     <span className="font-mono font-bold text-gray-300">{topic.participant_count}</span> 人参与
                   </div>
                   {/* Avatars preview */}
                   <div className="flex -space-x-2 ml-auto">
                     {topic.participants && topic.participants.slice(0, 5).map(uid => (
                       <UserAvatar 
                         key={uid}
                         userId={uid} 
                         nickname={users[uid]?.nickname || String(uid)} 
                         className="w-6 h-6 text-[10px] border border-black" 
                       />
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

