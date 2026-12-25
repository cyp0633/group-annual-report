import React, { useEffect, useState } from 'react';
import { ArrowUp } from 'lucide-react';
import { cn } from '../../utils/cn';
import { scrollBehavior } from '../../utils/motion';
import { monthId } from './topics';

const goTo = (month: string | null) => {
  const behavior = scrollBehavior();
  if (month) document.getElementById(monthId(month))?.scrollIntoView({ behavior });
  else window.scrollTo({ top: 0, behavior });
};

/**
 * Jumps between the months: a list beside them on a wide screen, a bar at the bottom of a
 * phone, where the thumb is. Lives inside the left column of the months.
 */
const MonthNav: React.FC<{ months: string[] }> = ({ months }) => {
  const [current, setCurrent] = useState<string | null>(null);

  useEffect(() => {
    // The month that crosses a line a third of the way down the screen
    const observer = new IntersectionObserver(entries => entries.forEach(e => {
      const month = e.target.id.slice(monthId('').length);
      setCurrent(now => (e.isIntersecting ? month : now === month ? null : now));
    }), { rootMargin: '-33% 0px -66% 0px' });
    months.forEach(m => {
      const section = document.getElementById(monthId(m));
      if (section) observer.observe(section);
    });
    return () => observer.disconnect();
  }, [months]);

  return (
    <nav
      aria-label="按月跳转"
      className={cn(
        'max-lg:fixed max-lg:inset-x-0 max-lg:bottom-0 max-lg:z-20 max-lg:flex max-lg:border-t max-lg:border-[#33333A] max-lg:bg-[#0F0F11] max-lg:px-1 max-lg:pb-[env(safe-area-inset-bottom)]',
        'lg:sticky lg:top-20 lg:flex lg:flex-col lg:items-start',
      )}
    >
      {months.map(m => (
        <button
          key={m}
          onClick={() => goTo(m)}
          aria-label={`${+m.slice(5)}月`}
          aria-current={current === m ? 'true' : undefined}
          className={cn(
            'tabular-nums max-lg:h-12 max-lg:min-w-0 max-lg:flex-1 max-lg:text-sm lg:h-9 lg:text-[15px]',
            current === m ? 'font-black text-[#ECEAE4] max-lg:shadow-[inset_0_2px_0_#ECEAE4] lg:text-[22px]' : 'text-[#9A978F] hover:text-[#ECEAE4]',
          )}
        >
          {+m.slice(5)}<span className="max-lg:hidden">月</span>
        </button>
      ))}
      <button onClick={() => goTo(null)} aria-label="回到顶部" className="flex items-center text-[#9A978F] hover:text-[#ECEAE4] max-lg:h-12 max-lg:flex-1 max-lg:justify-center lg:mt-2 lg:h-9">
        <ArrowUp size={17} aria-hidden="true" />
      </button>
    </nav>
  );
};

export default MonthNav;
