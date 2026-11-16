import { useCallback, useEffect, useState } from 'react';

export type Resource<T> =
  | { status: 'loading'; data?: undefined; error?: undefined }
  | { status: 'success'; data: T; error?: undefined }
  | { status: 'error'; data?: undefined; error: unknown };

type Settled<T> = { key: readonly unknown[]; state: Resource<T> };

function sameKey(a: readonly unknown[], b: readonly unknown[]): boolean {
  return a.length === b.length && a.every((value, index) => Object.is(value, b[index]));
}

/**
 * Loads data with explicit loading / success / error states and a `reload` function.
 * The loading state is derived (no synchronous setState in effects); results of superseded
 * requests (changed dependencies, unmounted screen) are ignored.
 */
export function useResource<T>(
  load: () => Promise<T>,
  deps: readonly unknown[],
): Resource<T> & { reload: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [settled, setSettled] = useState<Settled<T> | null>(null);
  const key = [...deps, attempt];

  useEffect(() => {
    let active = true;
    load()
      .then((data) => active && setSettled({ key, state: { status: 'success', data } }))
      .catch((error: unknown) => active && setSettled({ key, state: { status: 'error', error } }));
    return () => {
      active = false;
    };
    // `key` lists every input; `load` is recreated each render by design.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, key);

  const reload = useCallback(() => setAttempt((value) => value + 1), []);
  const state: Resource<T> = settled && sameKey(settled.key, key) ? settled.state : { status: 'loading' };
  return { ...state, reload };
}
