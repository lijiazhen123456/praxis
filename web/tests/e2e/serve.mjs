// Serve the built SPA for isolated browser tests, without sharing Umi's generated files.
import { createServer, request as proxyRequest } from 'node:http';
import { readFile } from 'node:fs/promises';
import { resolve, extname, sep } from 'node:path';

const root = resolve('dist');
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };
createServer(async (request, response) => {
  if (process.env.E2E_API_ORIGIN && request.url.startsWith('/api/')) {
    const upstream = new URL(request.url.replace(/^\/api/, ''), process.env.E2E_API_ORIGIN);
    const proxy = proxyRequest(upstream, { method: request.method, headers: request.headers }, (result) => {
      response.writeHead(result.statusCode, result.headers); result.pipe(response);
    });
    proxy.on('error', () => { response.writeHead(502); response.end('Test API unavailable'); });
    request.pipe(proxy); return;
  }
  try {
    const pathname = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
    let path = resolve(root, `.${pathname}`);
    if (path !== root && !path.startsWith(root + sep)) {
      response.writeHead(403); response.end(); return;
    }
    if (!extname(path)) path = resolve(root, 'index.html');
    const body = await readFile(path);
    response.writeHead(200, { 'Content-Type': mime[extname(path)] || 'application/octet-stream' });
    response.end(body);
  } catch {
    response.writeHead(404); response.end('Not found');
  }
}).listen(Number(process.env.PORT || 8011), '127.0.0.1');
