import { useCallback, useEffect, useRef, useState } from 'react';
import type { ReportPayload } from '../types/data';

const STORED_KEY = 'report-key';

/** An error answer of server/app.py, with its message for the reader. */
export class ApiError extends Error {
  status: number;
  wait?: number; // seconds until another mail can be sent

  constructor(status: number, message: string, wait?: number) {
    super(message);
    this.status = status;
    this.wait = wait;
  }
}

async function api<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/${path}`, init);
  } catch {
    throw new ApiError(0, '连不上服务器，请检查网络后再试。');
  }
  // Anything but JSON comes from a proxy in front of the server, or from no server at all.
  const data = await res.json().catch(() => null);
  if (!res.ok || data === null) throw new ApiError(res.status, data?.error ?? '报告服务暂时没有响应，请稍后再试。', data?.wait);
  return data;
}

const authorization = (key: string) => ({ Authorization: `Bearer ${encodeURIComponent(key)}` });

const reportHeaders = (): HeadersInit => authorization(localStorage.getItem(STORED_KEY) ?? '');

/** The illustration of the reader's own verdict. */
export const ILLUSTRATION = 'illustration';
export const monthPicture = (name: string) => `data/months/${name}`;

/** Loads what the server only gives to members. */
export const fetchPrivate = (path: string) => fetch(`/api/${path}`, { headers: reportHeaders() });
export const fetchSiteData = (name: string) => {
  const early = asked.get(name);
  asked.delete(name);
  return early ?? fetchPrivate(`data/${name}`);
};

const ON_EVERY_PAGE = ['meta.json', 'users.json', 'home.json'];
const ON_LANDING = ['global_stats.json', 'media_stats.json', 'hall_of_fame.json', 'time_rhythm.json'];
const asked = new Map<string, Promise<Response>>(); // each for the first who fetches it

/** Asks for the data while the key is still being checked, which saves a round trip. */
function askEarly(key: string) {
  asked.clear();
  for (const name of window.location.pathname === '/' ? [...ON_EVERY_PAGE, ...ON_LANDING] : ON_EVERY_PAGE) {
    const answer = fetch(`/api/data/${name}`, { headers: authorization(key) });
    answer.catch(() => {}); // for whoever fetches it to handle
    asked.set(name, answer);
  }
}

/** Has the member's link mailed to them. In a local preview (server/app.py --dev) the answer is the link itself. */
export const requestLink = (qq: string) => api<{ wait: number } | { link: string }>('link', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ qq }),
});

export interface Login {
  report: ReportPayload | null; // of the member who is logged in
  checking: boolean;
  error: string;
  retry: (() => void) | null; // the link may be fine, only the server did not answer
  logout: () => void;
}

/**
 * Lets a member in with the key of their link (/?key=...), which also opens their own report. The key
 * moves from the address bar into the browser's storage, so that an address copied from here does not
 * give it away.
 */
export function useLogin(): Login {
  const [report, setReport] = useState<ReportPayload | null>(null);
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState('');
  const [unanswered, setUnanswered] = useState<string | null>(null); // key
  const started = useRef(false);

  const enter = useCallback(async (key: string | null) => {
    if (key) {
      askEarly(key);
      try {
        const opened = await api<ReportPayload>('report', { headers: authorization(key) });
        localStorage.setItem(STORED_KEY, key);
        setReport(opened);
      } catch (err) {
        asked.clear();
        setError((err as Error).message);
        if ((err as ApiError).status !== 401) setUnanswered(key);
        else if (localStorage.getItem(STORED_KEY) === key) localStorage.removeItem(STORED_KEY);
      }
    }
    setChecking(false);
  }, []);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const address = new URL(window.location.href);
    const given = address.searchParams.get('key');
    if (given !== null) {
      address.searchParams.delete('key');
      window.history.replaceState(window.history.state, '', address.pathname + address.search + address.hash);
    }
    void (async () => enter(given || localStorage.getItem(STORED_KEY)))();
  }, [enter]);

  const logout = useCallback(() => {
    localStorage.removeItem(STORED_KEY);
    setReport(null);
  }, []);

  const retry = () => {
    setChecking(true);
    setError('');
    setUnanswered(null);
    enter(unanswered);
  };

  return { report, checking, error, retry: unanswered === null ? null : retry, logout };
}
