import { useEffect, useState } from 'react';
import { fetchPrivate } from './useLogin';

/**
 * A picture that only members get, as an address for an <img>. It has to be fetched with the
 * key and cannot be linked to. Null while it loads, without a path, and when there is none.
 */
export function usePrivateImage(path: string | null): string | null {
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    if (!path) return;
    let address: string | null = null;
    let gone = false;
    (async () => {
      try {
        const res = await fetchPrivate(path);
        if (!res.ok || !res.headers.get('Content-Type')?.startsWith('image/')) return;
        const blob = await res.blob();
        if (gone) return;
        address = URL.createObjectURL(blob);
        setSrc(address);
      } catch {
        // The page reads fine without its picture.
      }
    })();
    return () => {
      gone = true;
      if (address) URL.revokeObjectURL(address);
      setSrc(null);
    };
  }, [path]);

  return src;
}
