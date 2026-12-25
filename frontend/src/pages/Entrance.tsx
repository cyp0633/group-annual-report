import React from 'react';
import LoginForm from '../components/report/LoginForm';
import type { Login } from '../hooks/useLogin';

/** All a visitor sees of the site until they come in with their own link. */
const Entrance: React.FC<{ login: Login }> = ({ login: { checking, error, retry } }) => (
  <div className="flex min-h-dvh items-center justify-center bg-[#0F0F11] px-5 py-16 text-[#ECEAE4]">
    {checking ? <p className="text-sm text-[#9A978F]" role="status">加载中…</p> : retry ? (
      <div className="text-center" role="alert">
        <p className="text-sm text-[#C9C6BE]">{error}</p>
        <button type="button" onClick={retry} className="mt-5 h-11 rounded-lg bg-[#ECEAE4] px-7 font-bold text-[#0F0F11] transition-opacity hover:opacity-90">重试</button>
      </div>
    ) : <LoginForm notice={error} />}
  </div>
);

export default Entrance;
