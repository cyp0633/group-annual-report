import React from 'react';

interface RadarChartProps {
  data: Record<string, number>; // label -> value (0-1)
  size?: number;
}

const RadarChart: React.FC<RadarChartProps> = ({ data, size = 300 }) => {
  const labels = Object.keys(data);
  const values = Object.values(data);
  const numAxes = labels.length;
  
  if (numAxes === 0) return null;

  const centerX = size / 2;
  const centerY = size / 2;
  const radius = size * 0.35;
  
  // Calculate points for pentagon/hexagon
  const angleStep = (2 * Math.PI) / numAxes;
  
  const getPoint = (index: number, value: number) => {
    const angle = angleStep * index - Math.PI / 2; // Start from top
    const r = radius * value;
    return {
      x: centerX + r * Math.cos(angle),
      y: centerY + r * Math.sin(angle),
    };
  };
  
  const getAxisEnd = (index: number) => {
    const angle = angleStep * index - Math.PI / 2;
    return {
      x: centerX + radius * Math.cos(angle),
      y: centerY + radius * Math.sin(angle),
    };
  };
  
  // Build path for data polygon
  const dataPath = values.map((value, i) => {
    const point = getPoint(i, value);
    return `${i === 0 ? 'M' : 'L'} ${point.x},${point.y}`;
  }).join(' ') + ' Z';
  
  // Build grid circles
  const gridLevels = [0.2, 0.4, 0.6, 0.8, 1.0];
  
  return (
    <svg width={size} height={size} className="mx-auto">
      {/* Grid circles */}
      {gridLevels.map((level, i) => (
        <circle
          key={`grid-${i}`}
          cx={centerX}
          cy={centerY}
          r={radius * level}
          fill="none"
          stroke="rgba(255,255,255,0.1)"
          strokeWidth="1"
        />
      ))}
      
      {/* Axes */}
      {labels.map((_, i) => {
        const end = getAxisEnd(i);
        return (
          <line
            key={`axis-${i}`}
            x1={centerX}
            y1={centerY}
            x2={end.x}
            y2={end.y}
            stroke="rgba(255,255,255,0.2)"
            strokeWidth="1"
          />
        );
      })}
      
      {/* Data polygon */}
      <path
        d={dataPath}
        fill="rgba(34,211,238,0.3)"
        stroke="rgba(34,211,238,0.8)"
        strokeWidth="2"
      />
      
      {/* Data points */}
      {values.map((value, i) => {
        const point = getPoint(i, value);
        return (
          <circle
            key={`point-${i}`}
            cx={point.x}
            cy={point.y}
            r="4"
            fill="rgb(34,211,238)"
          />
        );
      })}
      
      {/* Labels */}
      {labels.map((label, i) => {
        const angle = angleStep * i - Math.PI / 2;
        const labelOffset = 25;
        const labelX = centerX + (radius + labelOffset) * Math.cos(angle);
        const labelY = centerY + (radius + labelOffset) * Math.sin(angle);
        
        return (
          <text
            key={`label-${i}`}
            x={labelX}
            y={labelY}
            textAnchor="middle"
            dominantBaseline="middle"
            className="text-xs fill-gray-300 font-bold"
          >
            {label}
          </text>
        );
      })}
    </svg>
  );
};

export default RadarChart;

