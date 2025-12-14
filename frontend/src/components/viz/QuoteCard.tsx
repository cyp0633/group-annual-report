import React from 'react';

interface QuoteCardProps {
  text: string;
  author: string;
  refs: number;
  className?: string;
}

const QuoteCard: React.FC<QuoteCardProps> = ({ text, author, refs, className = '' }) => {
  return (
    <div className={`bg-white/5 p-4 rounded-xl border-l-4 border-cyan-500 relative ${className}`}>
      <div className="absolute top-2 right-2 bg-cyan-950/50 text-cyan-400 text-xs px-2 py-1 rounded-full font-mono">
        {refs} 次引用
      </div>
      <p className="text-gray-300 leading-relaxed mb-2 pr-16 text-sm md:text-base">
        "{text}"
      </p>
      <div className="text-xs text-gray-500">
        —— {author}
      </div>
    </div>
  );
};

export default QuoteCard;

