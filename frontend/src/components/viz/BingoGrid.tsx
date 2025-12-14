import React from 'react';
import { motion } from 'framer-motion';

interface BadgeProps {
  unlocked: boolean;
  icon: string;
  text: string;
  delay?: number;
}

const Badge: React.FC<BadgeProps> = ({ unlocked, icon, text, delay = 0 }) => {
  return (
    <motion.div
      initial={{ scale: 0, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={{ delay, type: 'spring', stiffness: 200 }}
      className={`
        relative p-4 rounded-xl border-2 transition-all duration-300
        ${unlocked 
          ? 'bg-gradient-to-br from-yellow-900/50 to-orange-900/50 border-yellow-500/50 shadow-[0_0_20px_rgba(234,179,8,0.3)]' 
          : 'bg-black/30 border-gray-800 grayscale opacity-40'
        }
      `}
    >
      <div className="text-3xl mb-2 text-center">{icon}</div>
      <div className={`text-xs text-center font-bold ${unlocked ? 'text-yellow-400' : 'text-gray-600'}`}>
        {text}
      </div>
      {unlocked && (
        <div className="absolute -top-1 -right-1 w-5 h-5 bg-green-500 rounded-full flex items-center justify-center text-white text-xs">
          ✓
        </div>
      )}
    </motion.div>
  );
};

interface BingoGridProps {
  badges: Array<{
    unlocked: boolean;
    icon: string;
    text: string;
  }>;
}

const BingoGrid: React.FC<BingoGridProps> = ({ badges }) => {
  return (
    <div className="grid grid-cols-3 gap-4 max-w-md mx-auto">
      {badges.map((badge, idx) => (
        <Badge key={idx} {...badge} delay={idx * 0.1} />
      ))}
    </div>
  );
};

export default BingoGrid;
export { Badge };

