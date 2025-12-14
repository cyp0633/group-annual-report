import React from 'react';

interface StatCardProps {
  icon: string;
  label: string;
  value: string | number;
  className?: string;
}

const StatCard: React.FC<StatCardProps> = ({ icon, label, value, className = '' }) => {
  return (
    <div className={`bg-white/5 p-3 rounded-lg text-center ${className}`}>
      <div className="flex justify-center mb-1 text-xl">{icon}</div>
      <div className="text-xl font-bold text-white">{value}</div>
      <div className="text-[10px] uppercase text-gray-500 tracking-wider">{label}</div>
    </div>
  );
};

export default StatCard;

