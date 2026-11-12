import { useCallback, useEffect, useRef, useState } from 'react';

export function useResource(loader, enabled = true) {
  const [data, setData] = useState(null),
    [error, setError] = useState(''),
    [loading, setLoading] = useState(false);
  const sequence = useRef(0),
    alive = useRef(true),
    controller = useRef(null);
  const reload = useCallback(async () => {
    const id = ++sequence.current;
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setLoading(true);
    setError('');
    try {
      const next = await loader({ signal: current.signal });
      if (alive.current && id === sequence.current) setData(next);
      return next;
    } catch (failure) {
      if (failure.name !== 'AbortError' && alive.current && id === sequence.current)
        setError(failure.message);
      return null;
    } finally {
      if (alive.current && id === sequence.current) setLoading(false);
    }
  }, [loader]);
  useEffect(() => {
    alive.current = true;
    if (enabled) reload();
    return () => {
      alive.current = false;
      sequence.current++;
      controller.current?.abort();
    };
  }, [reload, enabled]);
  return { data, error, loading, reload, setData };
}

export function useExclusiveTask() {
  const lock = useRef(false),
    [busy, setBusy] = useState(''),
    [error, setError] = useState(null);
  const run = useCallback(async (label, operation) => {
    if (lock.current) return;
    lock.current = true;
    setBusy(label);
    setError(null);
    try {
      return await operation();
    } catch (failure) {
      setError(failure);
      return undefined;
    } finally {
      lock.current = false;
      setBusy('');
    }
  }, []);
  return { busy, run, error, clearError: () => setError(null) };
}
