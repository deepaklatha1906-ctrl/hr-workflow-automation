import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Run an async loader and keep its data/error/loading state.
 *
 * The loader is stored in a ref so callers can pass an inline closure without
 * re-triggering the request; pass `deps` to control when it refetches.
 */
export function useApi(loader, deps = [], { immediate = true } = {}) {
  const loaderRef = useRef(loader);
  loaderRef.current = loader;

  const [state, setState] = useState({
    data: null,
    error: null,
    loading: immediate,
  });
  const [version, setVersion] = useState(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!immediate && version === 0) return undefined;
    let active = true;
    setState((current) => ({ ...current, loading: true, error: null }));

    Promise.resolve(loaderRef.current())
      .then((data) => {
        if (!active) return;
        setState({ data, error: null, loading: false });
      })
      .catch((error) => {
        if (!active) return;
        setState({ data: null, error, loading: false });
      });

    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version, ...deps]);

  const reload = useCallback(() => setVersion((value) => value + 1), []);

  return { ...state, reload };
}
