// Renders window.renderFrame(i) of a page to PNG files. node render.mjs <page> <dir> <W> <H> <frames> <workers>
import { createServer } from "node:http";
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const [page, dir, W, H, N, workers] = process.argv.slice(2);
const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const types = { ".js": "text/javascript", ".mjs": "text/javascript", ".html": "text/html", ".json": "application/json" };
const server = createServer(async (q, r) => {
  const u = decodeURIComponent(q.url.split("?")[0]);
  const f = u === "/job.json" ? path.join(dir, "job.json") : path.normalize(path.join(root, u));
  if (u !== "/job.json" && !f.startsWith(root + path.sep)) return r.writeHead(403).end();
  try {
    const b = await readFile(f);
    r.writeHead(200, { "content-type": types[path.extname(f)] ?? "application/octet-stream" }).end(b);
  } catch {
    r.writeHead(404).end();
  }
}).listen(0, "127.0.0.1");
await new Promise((ok) => server.once("listening", ok));

const args = ["--use-gl=angle", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--no-sandbox"];
if (process.platform === "linux" && !process.env.VFX_GPU) args.push("--use-angle=swiftshader");
let next = 0;
const work = async () => {
  const browser = await chromium
    .launch({ executablePath: process.env.VFX_CHROMIUM || undefined, args })
    .catch((e) => { throw new Error(`Chromium did not start. Install Chrome, set VFX_CHROMIUM, or run "npx playwright-core install chromium".\n${e.message}`); });
  try {
    const p = await browser.newPage({ viewport: { width: 400, height: 400 } });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    await p.goto(`http://127.0.0.1:${server.address().port}/web/${page}.html`);
    await p.waitForFunction("window.ready === true", null, { timeout: 90000 }).catch(() => { throw new Error("Scene did not load: " + errors.join("\n")); });
    while (next < +N) {
      const i = next++;
      const url = await p.evaluate((k) => window.renderFrame(k), i);
      const shader = errors.find((e) => /shader error|not compiled/i.test(e));
      if (shader) throw new Error(shader);
      await writeFile(path.join(dir, String(i).padStart(5, "0") + ".png"), Buffer.from(url.slice(url.indexOf(",") + 1), "base64"));
    }
  } finally {
    await browser.close();
  }
};
try {
  await Promise.all(Array.from({ length: +workers }, work));
} catch (e) {
  console.error(e.message);
  process.exitCode = 1;
} finally {
  server.close();
}
