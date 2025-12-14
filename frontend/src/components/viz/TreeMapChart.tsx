import React from 'react';

interface TreeMapData {
  label: string;
  value: number;
  color?: string;
}

interface TreeMapChartProps {
  data: TreeMapData[];
  height?: number;
}

const TreeMapChart: React.FC<TreeMapChartProps> = ({ data, height = 200 }) => {
  if (!data || data.length === 0) return null;
  
  const total = data.reduce((sum, item) => sum + item.value, 0);
  
  // Sort by value descending
  const sorted = [...data].sort((a, b) => b.value - a.value);
  
  // Simple layout: calculate percentages
  const items = sorted.map((item, idx) => ({
    ...item,
    percentage: (item.value / total) * 100,
    color: item.color || `hsl(${(idx * 137.5) % 360}, 70%, 60%)`,
  }));
  
  return (
    <div className="w-full" style={{ height: `${height}px` }}>
      <div className="flex flex-wrap gap-2 h-full">
        {items.map((item, idx) => {
          const widthPercent = Math.sqrt(item.percentage) * 10; // Square root for better visual
          return (
            <div
              key={idx}
              className="flex items-center justify-center text-center p-2 rounded-lg overflow-hidden relative"
              style={{
                flexBasis: `${widthPercent}%`,
                flexGrow: item.percentage,
                backgroundColor: item.color,
                minWidth: '80px',
                minHeight: '60px',
              }}
              title={`${item.label}: ${item.value} (${item.percentage.toFixed(1)}%)`}
            >
              <div className="text-white text-xs font-bold drop-shadow-lg z-10">
                {item.label}
                <div className="text-[10px] opacity-80 mt-1">
                  {item.percentage.toFixed(0)}%
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default TreeMapChart;

