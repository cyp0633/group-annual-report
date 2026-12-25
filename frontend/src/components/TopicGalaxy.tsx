import React, { memo, useState } from 'react';
import { createPortal } from 'react-dom';
import type { UserMap } from '../types/data';
import type { HomeTopics, TopicStar } from '../types/topics';
import { Link, useNavigate } from 'react-router-dom';
import { FAMILIES, dateLabel, familyOf, plainText } from './timeline/topics';
import { isStill } from '../utils/motion';
import { hashToUnit, type Figure, type Sky, type StarPoint } from './sky';

const GLOW = 10; // px that the light of a star reaches past its edge
const ARRIVING = 1.2; // seconds until the last star is there

/**
 * An SVG, because the page is many screens long: the browser paints the part near the screen and
 * keeps scrolling smooth, where a canvas would have to hold all of it.
 */
const Stars = memo(function Stars({ width, height, points, figures }: { width: number; height: number; points: StarPoint[]; figures: Figure[] }) {
  const [screen] = useState(() => (isStill() ? 0 : window.scrollY + window.innerHeight)); // only what can be seen comes in one by one
  return (
    <svg width={width} height={height} className="block" aria-hidden="true">
      <defs>
        {[...FAMILIES.map(f => f.color), '#fff'].map(color => (
          <radialGradient key={color} id={`glow-${color.slice(1)}`}>
            <stop offset="0.3" stopColor={color} stopOpacity="0.5" />
            <stop offset="0.6" stopColor={color} stopOpacity="0.16" />
            <stop offset="1" stopColor={color} stopOpacity="0" />
          </radialGradient>
        ))}
      </defs>
      {figures.map(f => (
        <path key={f.id} d={f.lines.map(([a, b]) => `M${a.join()}L${b.join()}`).join('')} stroke="#fff" strokeOpacity="0.4" />
      ))}
      {points.map(({ star, x, y, r, bright }) => {
        const { color } = familyOf(star.category);
        const arrives = y < screen;
        return (
          <g
            key={star.id} data-star={star.id}
            className={arrives ? 'sky-star animate-star-in' : 'sky-star'}
            style={arrives ? { animationDelay: `${(hashToUnit(star.id) * ARRIVING).toFixed(2)}s` } : undefined}
          >
            {bright && <circle cx={x} cy={y} r={r + GLOW} fill={`url(#glow-${(star.highlight ? '#fff' : color).slice(1)})`} pointerEvents="none" />}
            <circle cx={x} cy={y} r={r} fill={color} fillOpacity={bright ? 1 : 0.6} stroke={star.highlight ? '#fff' : undefined} strokeWidth="1.5" />
          </g>
        );
      })}
    </svg>
  );
});

/** What a star is about, on the side of the pointer with more room. */
const StarCard: React.FC<{ star: TopicStar; storyline?: string; users: UserMap; x: number; y: number }> = ({ star, storyline, users, x, y }) => createPortal(
  <div
    className="pointer-events-none fixed z-50 w-max max-w-[282px] rounded border border-[#333] bg-[rgba(10,10,10,0.95)] p-[15px] text-white"
    style={{
      left: x, top: y,
      transform: `translate(${x > window.innerWidth / 2 ? 'calc(-100% - 16px)' : '16px'}, ${y > window.innerHeight / 2 ? 'calc(-100% - 8px)' : '8px'})`,
    }}
  >
    <div className="mb-1 font-bold">{plainText(star.title, users)}</div>
    <div className="mb-2.5 text-xs text-[#aaa]">
      {dateLabel(star.day)}，{star.messages}条
      {storyline && <><br />{plainText(storyline, users)}</>}
    </div>
    <div className="text-[13px] leading-[1.4]">{plainText(star.summary, users)}</div>
  </div>,
  document.body, // or the title covers it
);

interface TopicGalaxyProps {
  topics: HomeTopics;
  sky: Sky;
  users: UserMap;
  open: boolean; // nothing in front of it, so the constellations can have their names
}

/** One star is one conversation, its colour the kind of topic. The main storylines are constellations. */
const TopicGalaxy: React.FC<TopicGalaxyProps> = ({ topics, sky, users, open }) => {
  const navigate = useNavigate();
  const [near, setNear] = useState<{ star: TopicStar; x: number; y: number } | null>(null);
  const starAt = (e: React.SyntheticEvent) => {
    const id = (e.target as Element).closest<SVGGElement>('[data-star]')?.dataset.star;
    return id && topics.stars.find(s => s.id === id);
  };
  const onPointerOver = (e: React.PointerEvent) => {
    const star = e.pointerType === 'mouse' && starAt(e);
    setNear(star ? { star, x: e.clientX, y: e.clientY } : null);
  };
  const onClick = (e: React.MouseEvent) => {
    const star = starAt(e);
    if (star) navigate(`/timeline?i=${star.id}`);
  };

  return (
    <div className="relative h-full w-full">
      <div onPointerOver={onPointerOver} onPointerLeave={() => setNear(null)} onClick={onClick}>
        <Stars width={sky.width} height={sky.height} points={sky.points} figures={sky.figures} />
      </div>
      {near && <StarCard {...near} storyline={topics.constellations.find(c => c.id === near.star.storyline)?.title} users={users} />}
      {open && sky.figures.map(f => (
        <Link
          key={f.id} to={`/timeline?s=${f.id}`}
          className="absolute truncate py-1.5 text-center text-sm font-semibold text-white [text-shadow:0_0_6px_#000,0_0_6px_#000] hover:underline"
          style={{ left: f.box.left - 12, width: f.box.width + 24, top: f.box.top + f.box.height + 2 }}
        >
          {plainText(f.title, users)}
        </Link>
      ))}
    </div>
  );
};

export default TopicGalaxy;
