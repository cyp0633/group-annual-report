import React, { useContext, useId, useLayoutEffect, useRef, useState } from 'react';
import { FAMILIES, familyOf } from '../timeline/topics';
import { SkyContext, type StarPoint } from '../sky';

const BLUR = 12; // px, what `backdrop-blur-md` has
const REACH = 3 * BLUR; // px from the middle of a star to the end of its blurred light

// How a blurred dot fades from its middle to REACH
const FADE = Array.from({ length: 7 }, (_, i) => ({ offset: i / 6, opacity: i === 6 ? 0 : Math.exp(-((i / 2) ** 2) / 2) }));

/** The light of a dot spread by the blur, as the opacity in its middle. */
const spread = (area: number) => Math.min(area / (2 * Math.PI * BLUR ** 2), 1);

const lightsOf = ({ star, r, bright }: StarPoint) => {
  const dot = Math.PI * r ** 2;
  const { color } = familyOf(star.category);
  if (star.highlight) return [{ color, opacity: spread(dot) }, { color: '#fff', opacity: spread(dot * 0.35 + 2 * Math.PI * r) }];
  return [{ color, opacity: spread(bright ? dot * 1.6 : dot * 0.6) }]; // the glow counts too
};

interface View { left: number; top: number; width: number; height: number; slide: number }

/**
 * Frosted glass for a card: the stars behind it, blurred. `backdrop-filter` blurs again on every
 * frame that is scrolled, for each card. The sky keeps still, so this draws the blurred light once.
 * The card needs `relative isolate` and an opaque background. In a row that scrolls sideways, the
 * row has `data-slides` and keeps `--slide` at its scrollLeft.
 */
const Glass: React.FC = () => {
  const sky = useContext(SkyContext);
  const pane = useRef<HTMLSpanElement>(null);
  const [view, setView] = useState<View | null>(null);
  const id = useId();

  useLayoutEffect(() => {
    const el = pane.current;
    if (!sky || !el) return;
    // Not getBoundingClientRect: the card may be on its way in
    let left = 0;
    let top = 0;
    for (let at: HTMLElement | null = el; at && at !== sky.box.offsetParent; at = at.offsetParent as HTMLElement | null) {
      left += at.offsetLeft + (at === el ? 0 : at.clientLeft);
      top += at.offsetTop + (at === el ? 0 : at.clientTop);
    }
    const row = el.closest('[data-slides]');
    setView({ left, top, width: el.offsetWidth, height: el.offsetHeight, slide: row ? row.scrollWidth - row.clientWidth : 0 });
  }, [sky]);

  const behind = sky && view ? sky.points.filter(({ x, y }) => (
    x > view.left - view.slide - REACH && x < view.left + view.width + REACH && y > view.top - REACH && y < view.top + view.height + REACH
  )) : [];
  const lights = behind.flatMap(p => lightsOf(p).map((light, i) => ({ ...light, key: `${p.star.id}-${i}`, x: p.x - view!.left, y: p.y - view!.top })));
  const colors = [...FAMILIES.map(f => f.color), '#fff'].filter(color => lights.some(l => l.color === color));

  return (
    <span ref={pane} aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 overflow-hidden rounded-[inherit]">
      {lights.length > 0 && (
        <svg width="100%" height="100%" className="block animate-glass-in opacity-35 md:opacity-50">
          <defs>
            {colors.map(color => (
              <radialGradient key={color} id={`${id}${color.slice(1)}`}>
                {FADE.map(stop => <stop key={stop.offset} offset={stop.offset} stopColor={color} stopOpacity={stop.opacity} />)}
              </radialGradient>
            ))}
          </defs>
          <g style={view!.slide ? { transform: 'translateX(var(--slide, 0px))' } : undefined}>
            {lights.map(({ key, x, y, color, opacity }) => (
              <circle key={key} cx={x} cy={y} r={REACH} fill={`url(#${id}${color.slice(1)})`} fillOpacity={opacity} />
            ))}
          </g>
        </svg>
      )}
    </span>
  );
};

export default Glass;
