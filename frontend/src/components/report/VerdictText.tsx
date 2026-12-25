import React from 'react';
import type { UserMap, Verdict } from '../../types/data';
import { PeopleText } from '../timeline/People';
import { nameOf, plainText } from '../timeline/topics';

const MARK = /([①-⑳])/;
const SMALL = 'text-[13px] leading-relaxed text-[#55534D]';

interface Props {
  verdict: Verdict;
  uid: string;
  users: UserMap;
  year: string;
}

/** The verdict on the light card, set the way its style asks for. */
const VerdictText: React.FC<Props> = ({ verdict: v, uid, users, year }) => {
  const name = nameOf(users, uid);
  const say = (text: string) => <PeopleText text={text} users={users} faces={false} className="" />;
  const marked = (text: string) =>
    text.split(MARK).map((part, i) => (i % 2 ? <sup key={i} className="px-px text-[0.75em]">{part}</sup> : <React.Fragment key={i}>{say(part)}</React.Fragment>));
  const heading = (text: string) => <h3 className="mb-3 text-xl leading-snug font-black">{text}</h3>;
  const notes = (rows: React.ReactNode[]) => (
    <div className={`mt-4 flex flex-col gap-1 border-t border-[#C9C5BB] pt-3 ${SMALL}`}>{rows.map((row, i) => <div key={i}>{row}</div>)}</div>
  );

  switch (v.style) {
    case '原话集':
      return (
        <>
          {heading(`${name}语录`)}
          <ul className="flex flex-col gap-2.5">
            {v.quotes.map((q, i) => (
              <li key={i}>
                <div className={SMALL}>{q.month}月，{say(q.context)}</div>
                <div className="font-semibold">“{q.quote}”</div>
              </li>
            ))}
          </ul>
        </>
      );
    case '词条':
      return (
        <>
          {heading(name)}
          <p className="mb-3">〔名词〕{say(v.definition)}</p>
          <ol className="flex list-decimal flex-col gap-2.5 pl-5">
            {v.senses.map((s, i) => (
              <li key={i}>
                <span className="font-semibold">〔{s.label}〕</span>{say(s.meaning)}
                <div className={SMALL}>例：{say(s.example)}</div>
              </li>
            ))}
          </ol>
        </>
      );
    case '列传':
      return (
        <>
          {heading(plainText(v.title, users))}
          <div className="flex flex-col gap-2.5">
            {[...v.paragraphs, `太史公曰：${v.comment}`].map((p, i) => <p key={i}>{marked(p)}</p>)}
          </div>
          {notes(v.notes.map(note => <>{note.mark} {say(note.text)}</>))}
        </>
      );
    case '判词诗':
      return (
        <>
          {heading(v.title)}
          <div className="text-[17px] leading-loose">
            {v.lines.map((line, i) => i % 2 === 0 && (
              <div key={i}>
                <span className="inline-block">{line}，</span>
                <span className="inline-block">{v.lines[i + 1]}。</span>
              </div>
            ))}
          </div>
          {notes(v.notes.map(note => <>“{v.lines[note.line - 1]}”：{say(note.text)}</>))}
        </>
      );
    case '年终鉴定': {
      const list = (items: string[]) => <ol className="flex list-decimal flex-col gap-1 pl-5">{items.map((item, i) => <li key={i}>{say(item)}</li>)}</ol>;
      const rows: Array<[string, React.ReactNode]> = [
        ['主要事迹', list(v.achievements)],
        ['存在问题', list(v.problems)],
        ['整改措施', list(v.measures)],
        ['鉴定意见', say(v.conclusion)],
      ];
      return (
        <>
          {heading(`关于${name}同志${year}年度表现的鉴定`)}
          <p className="mb-3">{say(v.summary)}</p>
          <dl className="border-t border-[#0F0F11]">
            {rows.map(([label, value]) => (
              <div key={label} className="flex flex-col border-b border-[#C9C5BB] py-2.5 sm:flex-row sm:gap-4">
                <dt className="shrink-0 font-semibold sm:w-16">{label}</dt>
                <dd className="min-w-0 flex-1">{value}</dd>
              </div>
            ))}
          </dl>
        </>
      );
    }
  }
};

export default VerdictText;
