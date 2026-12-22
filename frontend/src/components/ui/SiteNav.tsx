import React from 'react';
import { Link, NavLink } from 'react-router-dom';
import { ChevronLeft } from 'lucide-react';
import { cn } from '../../utils/cn';

// One nav for every sub page. Same order as the buttons on the landing page.
const PAGES = [
  { to: '/report', label: '我的报告' },
  { to: '/timeline', label: '话题时间线' },
  { to: '/graph', label: '关系网' },
] as const;

interface SiteNavProps {
  className?: string;
}

const SiteNav: React.FC<SiteNavProps> = ({ className }) => (
  <nav
    aria-label="页面"
    className={cn(
      'flex h-14 w-full items-center justify-between gap-3 border-b border-white/10 bg-black/70 px-3 text-white backdrop-blur-md md:px-6',
      className,
    )}
  >
    <Link
      to="/"
      aria-label="返回群年报首页"
      className="group flex shrink-0 items-center gap-2 text-base font-black tracking-tight text-white transition-colors hover:text-gray-300 md:text-lg"
    >
      <span
        aria-hidden="true"
        className="flex h-7 w-7 items-center justify-center rounded-full border border-white/15 bg-white/5 text-gray-300 transition-colors group-hover:border-white/30 group-hover:bg-white/10 group-hover:text-white"
      >
        <ChevronLeft size={16} strokeWidth={2.5} className="-ml-px transition-transform group-hover:-translate-x-0.5" />
      </span>
      群年报
    </Link>
    <div className="flex shrink-0 rounded-full border border-white/10 bg-white/5 p-0.5 text-xs backdrop-blur-sm md:text-sm">
      {PAGES.map(p => (
        <NavLink
          key={p.to}
          to={p.to}
          className={({ isActive }) => cn(
            'rounded-full px-3 py-1 transition-colors md:px-4 md:py-1.5',
            isActive ? 'bg-white font-bold text-black' : 'text-gray-400 hover:text-white',
          )}
        >
          {p.label}
        </NavLink>
      ))}
    </div>
  </nav>
);

export default SiteNav;
