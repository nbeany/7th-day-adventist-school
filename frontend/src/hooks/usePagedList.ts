import { useCallback, useEffect, useRef, useState } from 'react';
import api from '../api/axios';

/** A list endpoint loaded one page at a time. Pass null to load nothing. */
export function usePagedList<T = any>(path: string | null) {
  const [items, setItems] = useState<T[]>([]);
  const [count, setCount] = useState(0);
  const [nextUrl, setNextUrl] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  // Only the newest request may update the list, so a slow answer to an
  // older search can't replace a newer one.
  const latest = useRef(0);

  const load = useCallback(async (url: string, append: boolean) => {
    const request = ++latest.current;
    setIsLoading(true);
    try {
      const res: any = await api.get(url);
      if (request !== latest.current) return;
      setItems((prev) => (append ? [...prev, ...res.data] : res.data));
      setCount(res.pagination?.count ?? res.data.length);
      setNextUrl(res.pagination?.next ?? null);
    } catch (error) {
      console.error(`Failed to load ${url}`, error);
    } finally {
      if (request === latest.current) setIsLoading(false);
    }
  }, []);

  const reload = useCallback(async () => {
    if (path) await load(path, false);
  }, [path, load]);

  useEffect(() => {
    if (path) {
      load(path, false);
    } else {
      setItems([]);
      setCount(0);
      setNextUrl(null);
    }
  }, [path, load]);

  const loadMore = nextUrl ? () => load(nextUrl, true) : null;
  return { items, count, isLoading, reload, loadMore };
}
