import type { IncomingMessage, ServerResponse } from 'node:http';
import { createBackendApp } from '../backend/app.js';

const app = createBackendApp();

export default function handler(req: IncomingMessage & { url?: string }, res: ServerResponse) {
  if (req.url) {
    const parsed = new URL(req.url, 'http://localhost');
    const forwardedPath = parsed.searchParams.get('__path');
    if (forwardedPath) {
      parsed.searchParams.delete('__path');
      const remainingQuery = parsed.searchParams.toString();
      req.url = forwardedPath + (remainingQuery ? `?${remainingQuery}` : '');
    }
  }
  return app(req as Parameters<typeof app>[0], res as Parameters<typeof app>[1]);
}
