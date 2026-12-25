import React from 'react';
import { motion } from 'framer-motion';
import { Link } from 'react-router-dom';
import type { UserMap } from '../../types/data';
import type { HomeTopic } from '../../types/topics';
import { Faces, PeopleText } from '../timeline/People';
import { dateLabel, plainText } from '../timeline/topics';
import Glass from './Glass';
import { reveal } from './reveal';

const ON_PHONE = 4;

const TopicCard: React.FC<{ topic: HomeTopic; users: UserMap; className: string; dateClass: string }> = ({ topic, users, className, dateClass }) => (
  <Link
    to={`/timeline?i=${topic.id}`}
    className={`relative isolate flex h-full flex-col rounded-xl border p-5 text-left bg-black transition-transform hover:scale-105 ${className}`}
  >
    <Glass />
    <span className={`text-sm font-bold ${dateClass}`}>{dateLabel(topic.day)}</span>
    <span className="mt-1 text-xl font-black leading-snug text-white">{plainText(topic.title, users)}</span>
    <span className="mt-2 mb-4 line-clamp-4 text-sm leading-relaxed text-gray-400">
      <PeopleText text={topic.summary} users={users} faces={false} className="font-semibold text-gray-100" />
    </span>
    <span className="mt-auto"><Faces people={topic.people} users={users} /></span>
  </Link>
);

/** The times most of the group was there. */
export const MomentsSection: React.FC<{ moments: HomeTopic[]; users: UserMap }> = ({ moments, users }) => (
  <section className="mt-16 pointer-events-auto">
    <motion.h2 {...reveal} className="mb-8 text-3xl font-bold">
      <span aria-hidden="true" className="mr-2">🎬</span>
      <span className="bg-linear-to-r from-violet-300 to-pink-400 bg-clip-text text-transparent">名场面</span>
    </motion.h2>
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
      {moments.map((m, n) => (
        <motion.div key={m.id} {...reveal} transition={{ delay: (n % 3) * 0.08 }} className={n >= ON_PHONE ? 'max-md:hidden' : ''}>
          <TopicCard topic={m} users={users} className="border-violet-400/30 bg-linear-to-br from-violet-900/30 to-pink-900/25" dateClass="text-violet-300" />
        </motion.div>
      ))}
    </div>
  </section>
);
