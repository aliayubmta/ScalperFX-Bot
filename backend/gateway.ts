import { ChildProcess, spawn } from 'child_process';
import express from 'express';
import http from 'http';
import path from 'path';
import { createServer as createViteServer } from 'vite';

const PORT = 3000;
const PYTHON_PORT = 8001;
const ROOT_DIR = process.cwd();

let pythonProc: ChildProcess | null = null;

function startPythonEngine(): void {
  const scriptPath = path.join(ROOT_DIR, 'python_engine', 'main.py');
  pythonProc = spawn('python3', [scriptPath], {
    cwd: ROOT_DIR,
    env: {
      ...process.env,
      PYTHON_API_PORT: String(PYTHON_PORT),
      PYTHONUNBUFFERED: '1',
    },
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  pythonProc.stdout?.on('data', (chunk) => {
    process.stdout.write(`[python-engine] ${chunk}`);
  });
  pythonProc.stderr?.on('data', (chunk) => {
    process.stderr.write(`[python-engine] ${chunk}`);
  });
  pythonProc.on('exit', (code, signal) => {
    if (code !== 0 && signal !== 'SIGTERM' && signal !== 'SIGINT') {
      console.error(`[python-engine] exited unexpectedly (code=${code}), restarting in 2s...`);
      setTimeout(startPythonEngine, 2000);
    }
  });
}

async function waitForPythonReady(timeoutMs = 15000): Promise<void> {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const ok = await new Promise<boolean>((resolve) => {
      const req = http.get(`http://127.0.0.1:${PYTHON_PORT}/api/health`, (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      });
      req.on('error', () => resolve(false));
      req.setTimeout(1000, () => {
        req.destroy();
        resolve(false);
      });
    });
    if (ok) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  console.warn('[backend] Python engine readiness check timed out; requests will retry proxy.');
}

function proxyToPython(req: express.Request, res: express.Response): void {
  const targetPath = req.originalUrl;
  const options: http.RequestOptions = {
    hostname: '127.0.0.1',
    port: PYTHON_PORT,
    path: targetPath,
    method: req.method,
    headers: {
      ...req.headers,
      host: `127.0.0.1:${PYTHON_PORT}`,
    },
  };

  const proxyReq = http.request(options, (proxyRes) => {
    res.writeHead(proxyRes.statusCode || 502, proxyRes.headers);
    proxyRes.pipe(res, { end: true });
  });

  proxyReq.on('error', (err) => {
    if (!res.headersSent) {
      res.status(503).json({
        error: 'Python AI Engine temporarily unavailable',
        detail: err.message,
      });
    }
  });

  req.pipe(proxyReq, { end: true });
}

export async function startGateway(): Promise<void> {
  startPythonEngine();
  await waitForPythonReady();

  const app = express();

  app.use('/api', proxyToPython);

  const isProd = process.env.NODE_ENV === 'production';
  if (isProd) {
    const distDir = path.join(ROOT_DIR, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  } else {
    const vite = await createViteServer({
      server: {
        middlewareMode: true,
        hmr: process.env.DISABLE_HMR !== 'true',
      },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`AegisQuant MT5 Operations Server listening on http://0.0.0.0:${PORT}`);
  });

  const shutdown = () => {
    server.close();
    if (pythonProc && !pythonProc.killed) {
      pythonProc.kill('SIGTERM');
    }
    process.exit(0);
  };

  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
}
