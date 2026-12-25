import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Dialog, DialogBackdrop, DialogPanel, DialogTitle } from '@headlessui/react';
import { ChevronLeft, X } from 'lucide-react';
import { cn } from '../../utils/cn';
import { SHEET_WIDTH, dataUrl, download, longImage } from '../../utils/longImage';

const BACKGROUND = '#0F0F11';
const PICTURE_WAIT = 5000; // for the illustration, which may still be on its way

const ICON = 'flex h-11 w-11 shrink-0 items-center justify-center text-[#9A978F] hover:text-[#ECEAE4]';
const BUTTON = 'h-12 flex-1 rounded-lg text-[15px] disabled:opacity-50 sm:h-11 sm:text-sm';
const MAIN = `${BUTTON} bg-[#ECEAE4] font-bold text-[#0F0F11] enabled:hover:bg-white`;
const OTHER = `${BUTTON} border border-[#3A3A40] enabled:hover:bg-[#1A1A1E]`;

export interface ShareSection {
  key: string;
  title: string;
  color: string;
}

interface Picture {
  of: string; // the sections in it
  blob: Blob;
  src: string;
}

interface Job {
  keys: string[];
  then: 'show' | 'save';
}

interface Props {
  open: boolean;
  onClose: () => void;
  sections: ShareSection[];
  /** What goes into the picture for these sections. */
  render: (keys: string[]) => React.ReactNode;
  ready: boolean; // everything for the picture has loaded
  fileName: string;
}

/** Picks sections of the report and joins them into one long picture, to save or to look at first. */
const ShareDialog: React.FC<Props> = ({ open, onClose, sections, render, ready, fileName }) => {
  const [left, setLeft] = useState<ReadonlySet<string>>(new Set()); // sections left out
  const [job, setJob] = useState<Job | null>(null);
  const [picture, setPicture] = useState<Picture | null>(null);
  const [showing, setShowing] = useState(false);
  const [failed, setFailed] = useState(false);
  const sheet = useRef<HTMLDivElement>(null);

  // A finger holds the picture to save it, a mouse goes for the download
  const [touch] = useState(() => window.matchMedia('(pointer: coarse)').matches);
  const keys = sections.map(s => s.key).filter(key => !left.has(key));
  const all = keys.length === sections.length;

  const toggle = (key: string) => setLeft(now => {
    const next = new Set(now);
    if (!next.delete(key)) next.add(key);
    return next;
  });

  const close = () => {
    setJob(null);
    onClose();
  };

  const start = (then: Job['then']) => {
    setFailed(false);
    if (picture?.of !== keys.join()) setJob({ keys, then });
    else if (then === 'save') download(picture.blob, fileName);
    else setShowing(true);
  };

  useEffect(() => {
    if (!job) return;
    let gone = false;
    // The short wait lets the sheet and the word cloud be drawn, and the button show what is going on
    const timer = setTimeout(async () => {
      try {
        if (!sheet.current) return;
        const blob = await longImage(sheet.current, BACKGROUND);
        // Not a blob address: the browsers inside QQ and WeChat cannot save a picture from one
        const made = { of: job.keys.join(), blob, src: await dataUrl(blob) };
        if (gone) return;
        setPicture(made);
        if (job.then === 'save') download(blob, fileName);
        else setShowing(true);
      } catch (err) {
        console.error('Failed to make the picture:', err);
        if (!gone) setFailed(true);
      }
      if (!gone) setJob(null);
    }, ready ? 150 : PICTURE_WAIT);
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [job, ready, fileName]);

  const file = picture && new File([picture.blob], fileName, { type: 'image/png' });
  const canShare = !!file && !!navigator.canShare?.({ files: [file] });
  const shareFile = () => {
    if (file) navigator.share({ files: [file] }).catch(() => { /* closed without sharing */ });
  };

  return (
    <>
      <Dialog open={open} onClose={close} className="relative z-50">
        <DialogBackdrop transition className="fixed inset-0 bg-black/70 transition-opacity duration-200 data-closed:opacity-0" />
        <div className="fixed inset-0 flex items-end justify-center sm:items-center sm:p-6">
          <DialogPanel
            transition
            className="flex max-h-[92dvh] w-full flex-col rounded-t-xl border-t border-[#26262A] bg-[#0F0F11] text-[#ECEAE4] transition duration-200 ease-out data-closed:translate-y-full sm:w-[460px] sm:rounded-xl sm:border sm:data-closed:translate-y-0 sm:data-closed:opacity-0"
          >
            <div className={cn('flex h-14 shrink-0 items-center border-b border-[#26262A] pr-1.5', showing ? 'pl-1.5' : 'pl-5')}>
              {showing && (
                <button onClick={() => setShowing(false)} aria-label="重新选章节" className={ICON}>
                  <ChevronLeft size={20} aria-hidden="true" />
                </button>
              )}
              <DialogTitle className="flex-1 text-[17px] font-black">分享长图</DialogTitle>
              {!showing && (
                <button
                  onClick={() => setLeft(new Set(all ? sections.map(s => s.key) : []))}
                  disabled={!!job}
                  className="h-11 px-3 text-sm text-[#9A978F] hover:text-[#ECEAE4]"
                >
                  {all ? '全不选' : '全选'}
                </button>
              )}
              <button onClick={close} aria-label="关闭" className={ICON}><X size={20} aria-hidden="true" /></button>
            </div>

            {showing && picture ? (
              <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain bg-black">
                <img src={picture.src} alt={`长图：${sections.filter(s => picture.of.split(',').includes(s.key)).map(s => s.title).join('、')}`} className="block w-full" />
              </div>
            ) : (
              <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain py-1.5">
                {sections.map(s => (
                  <label key={s.key} className="flex min-h-12 cursor-pointer items-center gap-3.5 px-5 hover:bg-[#1A1A1E] sm:min-h-11">
                    <input
                      type="checkbox"
                      checked={!left.has(s.key)}
                      onChange={() => toggle(s.key)}
                      disabled={!!job}
                      className="h-5 w-5 shrink-0 scheme-dark"
                      style={{ accentColor: s.color }}
                    />
                    <span className={cn('text-[15px]', left.has(s.key) && 'text-[#9A978F]')}>{s.title}</span>
                  </label>
                ))}
              </div>
            )}

            <div className="shrink-0 border-t border-[#26262A] px-5 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
              {failed && <p role="alert" className="mb-2.5 text-sm text-[#F08A6C]">没有拼成，少选几章再试一次。</p>}
              {showing && touch && <p className="mb-2.5 text-center text-[13px] text-[#9A978F]">长按图片可以保存</p>}
              <div className="flex gap-3">
                {showing ? (
                  <>
                    <button onClick={() => start('save')} className={canShare && touch ? OTHER : MAIN}>下载</button>
                    {canShare && <button onClick={shareFile} className={touch ? MAIN : OTHER}>发送到…</button>}
                  </>
                ) : (
                  <>
                    <button onClick={() => start('save')} disabled={!!job || !keys.length} className={touch ? OTHER : MAIN}>
                      {job?.then === 'save' ? '正在拼图…' : '直接下载'}
                    </button>
                    <button onClick={() => start('show')} disabled={!!job || !keys.length} className={touch ? MAIN : OTHER}>
                      {job?.then === 'show' ? '正在拼图…' : '先看看'}
                    </button>
                  </>
                )}
              </div>
            </div>
          </DialogPanel>
        </div>
      </Dialog>

      {/* What the picture is taken of: behind the page, never seen */}
      {job && createPortal(
        <div aria-hidden="true" inert className="pointer-events-none fixed top-0 left-0 -z-10 opacity-0">
          <div ref={sheet} data-share-sheet className="bg-[#0F0F11] text-[#ECEAE4]" style={{ width: SHEET_WIDTH }}>
            {render(job.keys)}
          </div>
        </div>,
        document.body,
      )}
    </>
  );
};

export default ShareDialog;
