/**
 * Playwright-driven Three.js contact sheet / inventory thumbnail renderer.
 *
 * Usage:
 *   node shoot.mjs '{"mode":"sheet","report":"...","glbDir":"...","output":"..."}'
 *   node shoot.mjs '{"mode":"thumb","glb":"...","output":"...","size":256}'
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));

function resolvePkg(name) {
  try {
    return require.resolve(name);
  } catch {
    return createRequire(path.join(process.cwd(), "package.json")).resolve(name);
  }
}

const { chromium } = await import(pathToFileURL(resolvePkg("playwright")).href);

const payload = JSON.parse(process.argv[2] || "{}");
const mode = payload.mode || "sheet";

const mime = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".mjs": "text/javascript",
  ".glb": "model/gltf-binary",
  ".wasm": "application/wasm",
  ".json": "application/json",
  ".webp": "image/webp",
  ".png": "image/png",
};

function ensureThreeVendor() {
  const vendor = path.join(here, "vendor", "three");
  if (fs.existsSync(path.join(vendor, "build", "three.module.js"))) return;
  let threeRoot;
  try {
    threeRoot = path.dirname(require.resolve("three/package.json"));
  } catch {
    threeRoot = path.dirname(
      createRequire(path.join(process.cwd(), "package.json")).resolve("three/package.json")
    );
  }
  fs.mkdirSync(path.join(here, "vendor"), { recursive: true });
  try {
    fs.symlinkSync(threeRoot, vendor, "dir");
  } catch (err) {
    if (err.code !== "EEXIST") throw err;
  }
}

ensureThreeVendor();

function createStaticServer(routes) {
  // routes: Array<{match: (url)=>string|null, file?: absolute, dir?: absolute}>
  return http.createServer((req, res) => {
    const urlPath = decodeURIComponent((req.url || "/").split("?")[0]);
    for (const route of routes) {
      const resolved = route.match(urlPath);
      if (!resolved) continue;
      const file = resolved;
      if (route.dir && !file.startsWith(path.resolve(route.dir))) {
        res.writeHead(403);
        return res.end();
      }
      fs.readFile(file, (err, buf) => {
        if (err) {
          res.writeHead(404);
          return res.end(String(err));
        }
        res.writeHead(200, {
          "Content-Type": mime[path.extname(file)] || "application/octet-stream",
          "Content-Length": buf.length,
        });
        res.end(buf);
      });
      return;
    }
    res.writeHead(404);
    res.end("not found");
  });
}

async function listen(server) {
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  return server.address().port;
}

async function withBrowser(fn) {
  const browser = await chromium.launch({
    headless: true,
    args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  });
  try {
    return await fn(browser);
  } finally {
    await browser.close();
  }
}

if (mode === "thumb") {
  const glb = path.resolve(payload.glb);
  const output = path.resolve(payload.output);
  const size = payload.size || 256;
  const glbDir = path.dirname(glb);
  const glbName = path.basename(glb);

  const server = createStaticServer([
    {
      dir: here,
      match: (u) => (u.startsWith("/helpers/") ? path.resolve(here, u.slice("/helpers/".length)) : null),
    },
    {
      dir: glbDir,
      match: (u) => (u.startsWith("/glb/") ? path.resolve(glbDir, decodeURIComponent(u.slice("/glb/".length))) : null),
    },
  ]);
  const port = await listen(server);
  try {
    await withBrowser(async (browser) => {
      const page = await browser.newPage({ viewport: { width: size, height: size } });
      await page.goto(`http://127.0.0.1:${port}/helpers/sheet.html`, {
        waitUntil: "load",
        timeout: 120000,
      });
      const dataUrl = await page.evaluate(
        async ({ url, size }) => {
          for (let i = 0; i < 200 && !window.__captureThumb; i++) {
            await new Promise((r) => setTimeout(r, 50));
          }
          if (!window.__captureThumb) throw new Error("thumb capture not ready");
          return await window.__captureThumb(url, size);
        },
        { url: `http://127.0.0.1:${port}/glb/${encodeURIComponent(glbName)}`, size }
      );
      const b64 = dataUrl.split(",")[1];
      fs.mkdirSync(path.dirname(output), { recursive: true });
      fs.writeFileSync(output, Buffer.from(b64, "base64"));
    });
  } finally {
    server.close();
  }
  process.exit(0);
}

// ---- Contact sheet ----
const reportPath = path.resolve(payload.report);
const glbDir = path.resolve(payload.glbDir);
const output = path.resolve(payload.output);
const title = payload.title || "SimReady · safe exports";

const report = JSON.parse(fs.readFileSync(reportPath, "utf8"));
const tmpReport = path.join(here, `.sheet-report-${process.pid}.json`);
const sheetReport = {
  ...report,
  items: (report.items || []).map((item) => ({
    ...item,
    output: item.output ? path.basename(item.output) : undefined,
  })),
};
fs.writeFileSync(tmpReport, JSON.stringify(sheetReport));

const server = createStaticServer([
  {
    match: (u) => (u === "/report.json" ? tmpReport : null),
  },
  {
    dir: here,
    match: (u) => (u.startsWith("/helpers/") ? path.resolve(here, u.slice("/helpers/".length)) : null),
  },
  {
    dir: glbDir,
    match: (u) =>
      u.startsWith("/glb/") ? path.resolve(glbDir, decodeURIComponent(u.slice("/glb/".length))) : null,
  },
]);
const port = await listen(server);

try {
  await withBrowser(async (browser) => {
    const page = await browser.newPage({ viewport: { width: 2200, height: 100 } });
    page.on("pageerror", (e) => console.error(String(e)));
    const q = new URLSearchParams({
      report: "/report.json",
      glbPrefix: "/glb/",
      title,
    });
    await page.goto(`http://127.0.0.1:${port}/helpers/sheet.html?${q}`, {
      waitUntil: "load",
      timeout: 120000,
    });
    await page.waitForFunction("window.__done === true", { timeout: 300000 });
    fs.mkdirSync(path.dirname(output), { recursive: true });
    // Playwright writes PNG; if the caller asked for .webp, write a .png sibling.
    const shotPath = output.endsWith(".webp") ? output.replace(/\.webp$/, ".png") : output;
    await page.screenshot({ path: shotPath, fullPage: true });
    if (shotPath !== output) {
      console.error(`sheet written as PNG: ${shotPath}`);
    }
  });
} finally {
  server.close();
  try {
    fs.unlinkSync(tmpReport);
  } catch {
    /* ignore */
  }
}
