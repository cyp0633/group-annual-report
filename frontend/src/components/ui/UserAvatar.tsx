import React, { useState } from 'react';

interface UserAvatarProps {
  userId: number | string;
  nickname: string;
  size?: 40 | 100 | 140 | 640;
  className?: string;
  avatarDataUrl?: string;
}

const UserAvatar: React.FC<UserAvatarProps> = ({
  userId,
  nickname,
  size = 100,
  className = '',
  avatarDataUrl,
}) => {
  const [imgError, setImgError] = useState(false);

  const avatarUrl = avatarDataUrl || `https://q1.qlogo.cn/g?b=qq&nk=${userId}&s=${size}`;

  if (imgError || !userId) {
    return (
      <div 
        className={`rounded-full bg-linear-to-br from-cyan-500 to-blue-600 flex items-center justify-center font-bold text-white ${className}`}
        title={nickname}
      >
        {(nickname || String(userId) || '?')[0]}
      </div>
    );
  }

  return (
    <img
      src={avatarUrl}
      alt={nickname}
      className={`rounded-full object-cover ${className}`}
      onError={() => setImgError(true)}
    />
  );
};

export default UserAvatar;
