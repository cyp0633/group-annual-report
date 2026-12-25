import React, { useEffect, useState } from 'react';
import { ApiError, requestLink } from '../../hooks/useLogin';

const BUTTON = 'mt-2 h-12 w-full rounded-lg bg-[#ECEAE4] font-bold text-[#0F0F11] transition-opacity hover:opacity-90 disabled:opacity-50';

/** Asks for a QQ number and has that member's link mailed to them. `notice` says why the last link failed. */
const LoginForm: React.FC<{ notice: string }> = ({ notice }) => {
  const [qq, setQQ] = useState('');
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(notice);
  const [wait, setWait] = useState(0);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const answer = await requestLink(qq);
      if ('link' in answer) {
        window.location.assign(answer.link);
        return;
      }
      setWait(answer.wait);
      setSentTo(qq);
    } catch (err) {
      setError((err as Error).message);
      if (err instanceof ApiError && err.wait) setWait(err.wait);
    } finally {
      setBusy(false);
    }
  };

  const waitText = wait >= 120 ? `${Math.ceil(wait / 60)}分钟` : `${wait}秒`;
  const status = <p className="mt-2 min-h-5 text-sm text-[#E4572E]" role="status">{error}</p>;

  return (
    <form onSubmit={send} className="w-full max-w-sm">
      <div className="mb-3 text-[13px] tracking-widest text-[#9A978F]">群聊年度报告</div>
      {sentTo === null ? (
        <>
          <h1 className="mb-2 text-3xl font-black">翻开群里的这一年</h1>
          <p className="mb-7 text-sm leading-relaxed text-[#9A978F]">只对群友开放。输入QQ号，专属链接会发到你的QQ邮箱，点开就能进来。</p>
          <label htmlFor="login-qq" className="sr-only">QQ号</label>
          <input
            id="login-qq" type="text" inputMode="numeric" autoComplete="username" placeholder="QQ号" autoFocus
            value={qq} onChange={e => { setQQ(e.target.value.replace(/\D/g, '')); setError(''); }}
            className="h-12 w-full rounded-lg border border-[#3A3A40] bg-[#16161A] px-4 text-lg placeholder:text-[#6E6B64] focus:border-[#ECEAE4] focus:outline-none"
          />
          {status}
          <button type="submit" disabled={busy || qq.length < 5 || wait > 0} className={BUTTON}>
            {busy ? '发送中…' : wait > 0 ? `${waitText}后可以再发` : '发送链接'}
          </button>
        </>
      ) : (
        <>
          <h1 className="mb-2 text-3xl font-black">去邮箱点开链接</h1>
          <p className="text-sm leading-relaxed text-[#9A978F]">
            已发到<span className="text-[#ECEAE4]">{sentTo}@qq.com</span>。这个链接可以反复打开，换设备也能用，只是别转发给别人。
          </p>
          {status}
          <button type="submit" disabled={busy || wait > 0} className={BUTTON}>
            {busy ? '发送中…' : wait > 0 ? `${waitText}后可以重发` : '重新发送'}
          </button>
          <button type="button" onClick={() => { setSentTo(null); setError(''); setWait(0); }} className="mt-3 py-1 text-sm text-[#9A978F] hover:text-[#ECEAE4]">
            换个QQ号
          </button>
          <p className="mt-5 text-xs leading-relaxed text-[#9A978F]">
            没收到？先看看垃圾箱。从没用过QQ邮箱的话，要先在手机QQ或 mail.qq.com 开通，再重新发送。
          </p>
        </>
      )}
    </form>
  );
};

export default LoginForm;
