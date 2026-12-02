import { spawn } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

// Launch the console on loopback port 18030 and fetch the demo asset first.
const root = "http://127.0.0.1:18030/";
await mkdir(".tmp", { recursive: true });
const browser = spawn(process.env.SENTINELIQ_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe",
  ["--headless", "--disable-background-networking", "--no-first-run", "--no-default-browser-check",
   "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
   "--user-data-dir=" + resolve(".tmp/browser-audit-" + randomUUID()), "about:blank"],
  { windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
function delay(ms) { return new Promise(resolve => setTimeout(resolve, ms)); }
const pending = new Map();
let socket, browserSocket, id = 0;
const exceptions = [];
const consoleErrors = [];
const origins = new Set();
function cdp(ws, method, params = {}) {
  return new Promise((resolve, reject) => {
    const request = ++id;
    pending.set(request, { resolve, reject });
    ws.send(JSON.stringify({ id: request, method, params }));
  });
}
function attach(ws) {
  ws.addEventListener("message", ({ data }) => {
    const msg = JSON.parse(data);
    if (msg.method === "Runtime.exceptionThrown") exceptions.push(msg.params.exceptionDetails.text);
    if (msg.method === "Log.entryAdded" && msg.params.entry.level === "error") {
      consoleErrors.push(msg.params.entry.text);
    }
    if (msg.method === "Network.requestWillBeSent" && /^https?:/.test(msg.params.request.url)) {
      origins.add(new URL(msg.params.request.url).origin);
    }
    if (!pending.has(msg.id)) return;
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
  });
  return new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
}
async function evaluate(source) {
  const result = await cdp(socket, "Runtime.evaluate", { expression: source, returnByValue: true, awaitPromise: true });
  if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
  return result.result.value;
}
async function until(source, label, timeout = 12000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    if (await evaluate(source)) return;
    await delay(150);
  }
  throw new Error("Timed out: " + label);
}
async function viewport(width, height) {
  await cdp(socket, "Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
}
async function capture(path) {
  const { data } = await cdp(socket, "Page.captureScreenshot", { format: "png" });
  await writeFile(path, Buffer.from(data, "base64"));
}

try {
  const endpoint = await Promise.race([
    new Promise((resolve, reject) => {
      let output = "";
      browser.stderr.on("data", chunk => {
        output += chunk;
        const match = output.match(/DevTools listening on (ws:\/\/[^\s]+)/);
        if (match) resolve(match[1]);
      });
      browser.once("exit", code => reject(new Error("Chrome exited " + code + " " + output)));
      browser.once("error", reject);
    }),
    delay(10000).then(() => { throw new Error("Chrome DevTools startup timed out"); }),
  ]);
  const page = (await (await fetch("http://" + new URL(endpoint).host + "/json/list")).json()).find(row => row.type === "page");
  browserSocket = new WebSocket(endpoint);
  await attach(browserSocket);
  socket = new WebSocket(page.webSocketDebuggerUrl);
  await attach(socket);
  await cdp(socket, "Log.enable");
  await cdp(socket, "Runtime.enable");
  await cdp(socket, "Page.enable");
  await cdp(socket, "Network.enable");
  await cdp(socket, "Network.setBlockedURLs", { urls: ["https://*"] });
  await viewport(1440, 900);
  await cdp(socket, "Page.navigate", { url: root });
  await until("document.querySelector('#fixture option[value=patrol-a]')", "replay source");
  await evaluate("document.querySelector('#fixture').value='patrol-a'; document.querySelector('#start').click()");
  await until("/complete.*patrol-a/i.test(document.querySelector('#replay-state').textContent) && !document.querySelector('#start').disabled", "simulation complete");
  await until("document.querySelector('#alerts').textContent.includes('Continuous gate')", "incident queue updates");
  await until("document.querySelector('#memory-clock').textContent.includes('2026-11-29')", "visible replay source clock");
  await capture("artifacts/console-desktop.png");
  await viewport(390, 844);
  await delay(250);
  assert(await evaluate("document.documentElement.scrollWidth <= innerWidth"), "narrow page has horizontal overflow");
  await capture("artifacts/console-narrow.png");
  await viewport(1440, 900);
  await evaluate("document.querySelector('#question').value='Is there a truck at the garage?'; document.querySelector('#ask').click()");
  await until("/present/i.test(document.querySelector('#conversation').textContent)", "evidence-grounded analyst answer");
  await evaluate("document.querySelector('#search-form [name=category]').value='truck'; document.querySelector('#search-form').requestSubmit()");
  await until("document.querySelector('#frames').textContent.includes('blue truck')", "indexed search");
  await until("!document.querySelector('#start').disabled && document.querySelector('#fixture option[value=drone-cached]')", "cached video source available");
  await evaluate("document.querySelector('#fixture').value='drone-cached'; document.querySelector('#speed').value='25'; document.querySelector('#replay-form').requestSubmit()");
  await until("/complete/i.test(document.querySelector('#replay-state').textContent) && /cached/i.test(document.querySelector('#mode').textContent)", "cached video replay", 30000);
  await until("document.querySelector('#video').readyState >= 1 && document.querySelector('#video').duration > 30", "video metadata");
  await evaluate("document.querySelector('#summary-mission').value='drone-cached'; document.querySelector('#summarize').click()");
  await until("document.querySelector('#summary').textContent.includes('Sampled visual descriptions')", "video summary");
  assert(await evaluate("document.querySelector('#summary').textContent.includes('Unscheduled frames')"));
  assert.deepEqual(exceptions, []);
  assert.deepEqual(consoleErrors, []);
  assert.deepEqual([...origins], [new URL(root).origin]);
  console.log("Chrome desktop 1440x900 and narrow 390x844, replay clock, alerts, Q&A, search, cached video and summary: PASS");
  console.log("Observed page request origins: " + [...origins].join(", "));
} finally {
  if (browserSocket?.readyState === WebSocket.OPEN) {
    browserSocket.send(JSON.stringify({ id: ++id, method: "Browser.close" }));
    await Promise.race([new Promise(resolve => browser.once("exit", resolve)), delay(1500)]);
  }
  if (browser.exitCode === null) browser.kill();
  socket?.close();
  browserSocket?.close();
}
