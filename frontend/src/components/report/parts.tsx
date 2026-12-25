import React, { useState } from 'react';
import { cn } from '../../utils/cn';

/** A number or phrase picked out in the chapter's colour. */
export const Hl: React.FC<{ color: string; children: React.ReactNode }> = ({ color, children }) => (
  <span style={{ color }}>{children}</span>
);

/** A figure with its caption underneath. */
export const Fig: React.FC<{ value: React.ReactNode; caption: React.ReactNode; small?: boolean }> = ({ value, caption, small }) => (
  <div>
    <div className={cn('font-semibold tabular-nums', small ? 'text-xl lg:text-2xl' : 'text-[22px] lg:text-[28px]')}>{value}</div>
    <div className="mt-0.5 text-xs text-[#9A978F]">{caption}</div>
  </div>
);

/**
 * An optional illustration. Renders nothing without a source, or when the
 * image fails, so a chapter without one keeps its layout.
 */
export const Illustration: React.FC<{ src?: string; color: string; className?: string }> = ({ src, color, className }) => {
  const [failed, setFailed] = useState(false);
  if (!src || failed) return null;
  return (
    <img
      src={src}
      alt=""
      aria-hidden="true"
      loading="lazy"
      onError={() => setFailed(true)}
      className={cn('object-cover', className)}
      style={{ background: color }}
    />
  );
};

/** 24 bars, one per hour, with the peak hour in the accent colour. */
export const HourBars: React.FC<{ hours: number[]; peak: number | null; color: string; className?: string }> = ({ hours, peak, color, className }) => {
  const max = Math.max(...hours, 1);
  return (
    <div className={className}>
      <div className="flex h-20 items-end gap-[2px] lg:h-28 lg:gap-[3px]" role="img" aria-label={`每小时发言分布，峰值在${peak ?? '-'}点`}>
        {hours.map((v, i) => (
          <div
            key={i}
            className="flex-1"
            title={`${i}点，${v}条`}
            style={{ height: `${Math.max(2, (v / max) * 100)}%`, background: i === peak ? color : '#4A4636' }}
          />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-xs text-[#9A978F]">
        <span>0时</span><span>6</span><span>12</span><span>18</span><span>23</span>
      </div>
    </div>
  );
};

interface ChapterSectionProps {
  id?: string;
  number: number;
  title: string;
  color: string;
  illustration?: string;
  statement: React.ReactNode;
  children?: React.ReactNode;
}

/**
 * One chapter: a coloured label, a sentence carrying the main numbers, then
 * the detail. The illustration sits beside the sentence on wide screens and
 * in the label row on phones.
 */
export const ChapterSection = React.forwardRef<HTMLElement, ChapterSectionProps>(
  ({ id, number, title, color, illustration, statement, children }, ref) => {
    return (
      <section ref={ref} id={id} className="scroll-mt-40 border-t border-[#26262A] py-8 lg:scroll-mt-24 lg:py-11">
        <div className="flex items-start justify-between gap-7">
          <div className="min-w-0 flex-1">
            <div className="flex items-end justify-between gap-3">
              <div className="flex items-center gap-3 text-sm lg:text-[15px]">
                <span className="font-black tabular-nums" style={{ color }}>{String(number).padStart(2, '0')}</span>
                <span className="h-3.5 w-px bg-[#3A3A40]" />
                <span className="tracking-widest text-[#9A978F]">{title}</span>
              </div>
              <Illustration src={illustration} color={color} className="aspect-square w-24 lg:hidden" />
            </div>
            <h2 className="mt-3 mb-5 max-w-[780px] text-2xl leading-normal font-black lg:mt-3.5 lg:mb-6 lg:text-[32px]">{statement}</h2>
          </div>
          <Illustration src={illustration} color={color} className="mt-2 hidden aspect-square w-[200px] shrink-0 lg:block" />
        </div>
        {children}
      </section>
    );
  },
);
ChapterSection.displayName = 'ChapterSection';
