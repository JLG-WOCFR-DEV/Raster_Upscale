// Browsers cache a failed module fetch. A new React.lazy alone cannot retry it.
// Only retry the named, hashed app chunk at this document's own origin.
export function failedDialogChunk(
  reason: unknown,
  chunkName: string,
  location: string,
): URL | null {
  const message = reason instanceof Error ? reason.message : String(reason);
  const candidate = message.match(/(?:https?|tauri):\/\/[^\s)]+/)?.[0];
  if (!candidate) return null;
  try {
    const url = new URL(candidate);
    const page = new URL(location);
    if (url.origin !== page.origin || url.protocol !== page.protocol || url.host !== page.host)
      return null;
    if (!new RegExp(`^/assets/${chunkName}-[A-Za-z0-9_-]+\\.js$`).test(url.pathname)) return null;
    url.search = "";
    url.hash = "";
    return url;
  } catch {
    return null;
  }
}

export function retryDialogImport<T>(load: () => Promise<T>, chunkName: string): () => Promise<T> {
  let failed: URL | null = null;
  let attempt = 0;
  return async () => {
    try {
      if (!failed) return await load();
      const retry = new URL(failed);
      retry.searchParams.set("dialog-retry", String(++attempt));
      return (await import(/* @vite-ignore */ retry.href)) as T;
    } catch (reason) {
      failed = failedDialogChunk(reason, chunkName, window.location.href) ?? failed;
      throw reason;
    }
  };
}
