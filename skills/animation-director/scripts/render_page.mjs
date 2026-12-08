#!/usr/bin/env node
// render_page.mjs - render a "frame contract" page to an MP4 or to PNG stills.
//
//   node render_page.mjs <page.html> --out out.mp4 [--start 0 --end 149] [--scale 1] [--crf 16] [--force]
//   node render_page.mjs <page.html> --stills 0,45,90 --dir stills/ [--scale 1] [--force]
//
// The frame contract the page must follow:
//   window.SCENE = { width, height, fps, frames }
//   window.renderFrame(n)   draws frame n completely from n alone (may be async) and resolves when it is drawn
//   window.HITS (optional)  [{ frame, name }], written next to the MP4 as <out>.hits.json for the sound pass
// The page is opened as page.html?frame=<first>, which tells it not to start its own playback loop.
//
// Exit codes: 0 done, 1 the page failed (page error, console error, bad SCENE, ffmpeg error),
//             2 Playwright or ffmpeg is missing, 3 wrong arguments or the output already exists.
// A console "Failed to load resource" for a URL that carries ?optional is ignored (a local-then-CDN import).

import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
import { spawn, spawnSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

const die = (code, msg) => { console.error(msg); process.exit(code) }
const USAGE = 'usage: node render_page.mjs <page.html> --out out.mp4 [--start 0 --end N] [--scale 1] [--crf 16] [--force]\n' +
              '       node render_page.mjs <page.html> --stills 0,45,90 --dir stills/ [--scale 1] [--force]'

// ---------- arguments ----------
const opt = { start: '0', end: null, scale: '1', crf: '16', force: false, out: null, stills: null, dir: 'stills' }
let pageArg = null
for (let a = process.argv.slice(2), i = 0; i < a.length; i++) {
  if (a[i] === '--force') opt.force = true
  else if (a[i].startsWith('--') && a[i].slice(2) in opt && i + 1 < a.length) opt[a[i].slice(2)] = a[++i]
  else if (!a[i].startsWith('--') && !pageArg) pageArg = a[i]
  else die(3, `unknown or incomplete argument: ${a[i]}\n${USAGE}`)
}
if (!pageArg || (!opt.out && !opt.stills) || (opt.out && opt.stills)) die(3, USAGE)
const pagePath = path.resolve(pageArg)
if (!fs.existsSync(pagePath)) die(3, `page not found: ${pagePath}`)
const pageDir = path.dirname(pagePath)
const scale = Number(opt.scale)
if (!(scale > 0 && scale <= 4)) die(3, '--scale must be a number between 0 and 4')
const outPath = opt.out && path.resolve(opt.out)
if (outPath && fs.existsSync(outPath) && !opt.force) die(3, `output exists, not overwritten (add --force): ${outPath}`)

// ---------- dependencies: one clear line and exit 2 when one is missing ----------
function loadPlaywright() {
  const here = path.dirname(fileURLToPath(import.meta.url))
  for (const root of [pageDir, here, process.cwd()]) {       // nearest node_modules upward from each (NODE_PATH also counts)
    try { return createRequire(path.join(root, 'noop.js'))('playwright') } catch { /* try the next place */ }
  }
  const g = spawnSync('npm', ['root', '-g'], { encoding: 'utf8', shell: true })   // a global install
  try { return createRequire(import.meta.url)(path.join((g.stdout || '').trim(), 'playwright')) } catch { /* not there */ }
  die(2, 'Playwright is missing: run "npm install playwright && npx playwright install chromium" in the page\'s folder, then render again')
}
if (outPath && spawnSync('ffmpeg', ['-version']).error)
  die(2, 'ffmpeg is missing: install it (Windows "winget install Gyan.FFmpeg", macOS "brew install ffmpeg", Linux "sudo apt install ffmpeg"), reopen the terminal, then render again')
const { chromium } = loadPlaywright()

// ---------- a tiny static server for the page's folder (ES modules and fetch need http, not file://) ----------
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css',
  '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
  '.svg': 'image/svg+xml', '.gif': 'image/gif', '.woff': 'font/woff', '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.otf': 'font/otf',
  '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.wasm': 'application/wasm', '.mp3': 'audio/mpeg', '.wav': 'audio/wav' }
const server = http.createServer((req, res) => {
  let rel = '/'
  try { rel = decodeURIComponent(new URL(req.url, 'http://x').pathname) } catch { /* answered 404 below */ }
  const file = path.join(pageDir, rel)
  if (rel === '/favicon.ico') { res.writeHead(204); return res.end() }          // browsers ask for it; a 404 would be a console error
  if (!file.startsWith(pageDir + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { res.writeHead(404); return res.end('not found') }
  res.writeHead(200, { 'content-type': MIME[path.extname(file).toLowerCase()] || 'application/octet-stream', 'cache-control': 'no-store' })
  fs.createReadStream(file).pipe(res)
})
await new Promise(ok => server.listen(0, '127.0.0.1', ok))

// ---------- browser ----------
let browser, ff = null, ffLog = ''
try {
  // the software GL flag keeps WebGL available in headless Chromium on machines where the GPU is not used
  browser = await chromium.launch({ args: ['--force-color-profile=srgb', '--hide-scrollbars', '--disable-lcd-text', '--enable-unsafe-swiftshader'] })
} catch (e) {
  server.close()
  die(2, /Executable doesn't exist/i.test(String(e.message))
    ? 'The Playwright browser is missing: run "npx playwright install chromium", then render again'
    : `the browser could not start: ${String(e.message).split('\n')[0]}`)
}
const context = await browser.newContext({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: scale })
const page = await context.newPage()

// any page error or console error stops the render
let stop
const stopped = new Promise((_, no) => { stop = no })
stopped.catch(() => {})
page.on('pageerror', e => stop(new Error(`page error: ${e.stack || e.message}`)))
page.on('crash', () => stop(new Error('the page crashed (out of memory?)')))
page.on('console', m => {
  if (m.type() !== 'error') return
  const url = m.location().url || ''
  if (/^Failed to load resource/.test(m.text()) && /[?&]optional\b/.test(url)) return
  stop(new Error(`console error: ${m.text()}${url ? `\n  at ${url}:${m.location().lineNumber}` : ''}`))
})
const within = (ms, what, p) => Promise.race([p, stopped,
  new Promise((_, no) => setTimeout(() => no(new Error(`${what} did not finish in ${ms / 1000} s`)), ms).unref())])

async function cleanup() {
  await browser.close().catch(() => {})
  server.close()
}

try {
  // ---------- open the page and read SCENE ----------
  const firstGuess = opt.stills ? parseInt(opt.stills, 10) || 0 : parseInt(opt.start, 10) || 0
  const url = `http://127.0.0.1:${server.address().port}/${encodeURIComponent(path.basename(pagePath))}?frame=${firstGuess}`
  await within(60000, 'loading the page', page.goto(url, { waitUntil: 'load' }))
  await within(60000, 'waiting for window.SCENE and window.renderFrame',
    page.waitForFunction(() => window.SCENE && typeof window.renderFrame === 'function', null, { timeout: 0 }))
  const S = await page.evaluate(() => ({ ...window.SCENE }))
  for (const k of ['width', 'height', 'fps', 'frames'])
    if (!(Number.isFinite(S[k]) && S[k] > 0)) throw new Error(`window.SCENE.${k} must be a positive number, got ${S[k]}`)
  await page.setViewportSize({ width: Math.round(S.width), height: Math.round(S.height) })
  await page.evaluate(() => new Promise(r => requestAnimationFrame(() => r())))   // let the new size lay out

  // ---------- which frames ----------
  const last = S.frames - 1
  const list = opt.stills
    ? opt.stills.split(',').map(s => Number(s.trim()))
    : Array.from({ length: (opt.end === null ? last : Number(opt.end)) - Number(opt.start) + 1 }, (_, i) => Number(opt.start) + i)
  if (!list.length || list.some(n => !Number.isInteger(n) || n < 0 || n > last))
    throw new Error(`frames must be whole numbers from 0 to ${last} (this scene has ${S.frames} frames)`)

  // ---------- where the frames go ----------
  const stillDir = path.resolve(opt.dir)
  const stillFile = n => path.join(stillDir, `frame_${String(n).padStart(5, '0')}.png`)
  if (opt.stills) {
    fs.mkdirSync(stillDir, { recursive: true })
    const taken = list.map(stillFile).filter(f => fs.existsSync(f))
    if (taken.length && !opt.force) { await cleanup(); die(3, `still exists, not overwritten (add --force): ${taken[0]}`) }
  } else {
    fs.mkdirSync(path.dirname(outPath), { recursive: true })
    // PNG frames in on stdin; H.264 out. Even size for yuv420p, and BT.709 so the colours match the page.
    ff = spawn('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'image2pipe', '-framerate', String(S.fps), '-c:v', 'png', '-i', '-',
      '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv,format=yuv420p',
      '-c:v', 'libx264', '-preset', 'medium', '-crf', String(opt.crf), '-r', String(S.fps),
      '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-movflags', '+faststart', outPath],
    { stdio: ['pipe', 'ignore', 'pipe'] })
    ff.stderr.on('data', d => { ffLog += d })
    ff.stdin.on('error', () => {})                                               // reported through the exit code below
    ff.on('close', code => { if (code) stop(new Error(`ffmpeg failed (exit ${code}):\n${ffLog.trim()}`)) })
  }

  // ---------- the loop: draw frame n, screenshot it, hand it on ----------
  const t0 = Date.now()
  for (let i = 0; i < list.length; i++) {
    const n = list[i]
    await within(120000, `renderFrame(${n})`, page.evaluate(f => window.renderFrame(f), n))
    const png = await within(60000, `screenshot of frame ${n}`, page.screenshot({ type: 'png' }))
    if (opt.stills) fs.writeFileSync(stillFile(n), png)
    else if (!ff.stdin.write(png)) await within(120000, 'ffmpeg', new Promise(ok => ff.stdin.once('drain', ok)))
    if ((i + 1) % 30 === 0 || i + 1 === list.length) console.log(`frame ${i + 1}/${list.length}`)
  }
  const perFrame = (Date.now() - t0) / 1000 / list.length

  if (ff) {
    const done = new Promise(ok => ff.once('close', ok))
    ff.stdin.end()
    const code = await within(300000, 'ffmpeg', done)
    if (code) throw new Error(`ffmpeg failed (exit ${code}):\n${ffLog.trim()}`)
    const hits = await page.evaluate(() => Array.isArray(window.HITS) ? window.HITS : null)
    if (hits) {                                                                  // frames and seconds counted from the clip's first frame
      const rows = hits.filter(h => h.frame >= list[0] && h.frame <= list[list.length - 1])
        .map(h => ({ frame: h.frame - list[0], time: +((h.frame - list[0]) / S.fps).toFixed(3), name: h.name }))
      fs.writeFileSync(outPath.replace(/\.[^.]+$/, '') + '.hits.json', JSON.stringify(rows, null, 2))
    }
  }
  await cleanup()
  const size = `${Math.round(S.width * scale)}x${Math.round(S.height * scale)}`
  console.log(`done: ${list.length} frame${list.length > 1 ? 's' : ''} at ${size}, ${perFrame.toFixed(3)} s per frame -> ${opt.stills ? stillDir : outPath}` +
    (opt.stills ? '' : ` (${S.fps} fps, ${(list.length / S.fps).toFixed(2)} s)`))
} catch (e) {
  if (ff) { ff.kill(); try { fs.rmSync(outPath, { force: true }) } catch { /* nothing to remove */ } }
  await cleanup()
  die(1, `render stopped: ${e.message}`)
}
