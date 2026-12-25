/** The system asks for less motion. Components of framer-motion have useReducedMotion for this. */
export const isStill = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export const scrollBehavior = (): ScrollBehavior => (isStill() ? 'auto' : 'smooth');
