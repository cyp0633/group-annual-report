import type { Variants } from 'framer-motion';

const viewport = { once: true, margin: '-40px' };

/** A part of the landing page comes in when the reader gets there, and only once. */
export const reveal = {
  initial: { opacity: 0, y: 20 },
  whileInView: { opacity: 1, y: 0 },
  viewport,
};

/** On an element whose parts, or itself, have `inTurn` for variants. */
export const revealParts = { initial: 'hidden', whileInView: 'shown', viewport };

/** The same as `reveal`, `custom` seconds later. */
export const inTurn: Variants = {
  hidden: { opacity: 0, y: 20 },
  shown: (delay: number) => ({ opacity: 1, y: 0, transition: { delay } }),
};
