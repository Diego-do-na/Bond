import { useEffect, useState } from "react";

export type AppRoute = {
  appId: string;
  viewName: string;
};

export type RouteResult =
  | { route: AppRoute; error: null }
  | { route: null; error: string };

export function parseHash(hash: string): RouteResult {
  const match = hash.match(/^#\/apps\/([^/]+)\/([^/]+)\/?$/);
  if (!match) {
    return {
      route: null,
      error: "No encontramos esta ruta. Abre una mini-app desde su enlace.",
    };
  }

  try {
    return {
      route: {
        appId: decodeURIComponent(match[1]),
        viewName: decodeURIComponent(match[2]),
      },
      error: null,
    };
  } catch {
    return {
      route: null,
      error: "El enlace de esta mini-app no es válido.",
    };
  }
}

export function useHashRoute(): RouteResult {
  const [hash, setHash] = useState(() => window.location.hash);

  useEffect(() => {
    const updateHash = () => setHash(window.location.hash);
    window.addEventListener("hashchange", updateHash);
    return () => window.removeEventListener("hashchange", updateHash);
  }, []);

  return parseHash(hash);
}
