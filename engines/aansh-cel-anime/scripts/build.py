"""Cel-anime music video edit.
1) cut every chosen clip window to its beat-snapped slot, upscale to 1080p, grade per era
2) concat to work/base.mp4
3) composite yellow hand-lettered lyrics (word-by-word, forced-aligned) + grain + fades, mux the song
Run: python build.py [--only-lyrics] [--preview a b]
"""
import json, subprocess, sys, os, math, bisect
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from shots import SHOTS

W, H, FPS = 1920, 1080, 30
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
SONG = 'work/song.wav'
DUR = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', SONG]))
CLIPS = {c['id']: c for c in json.load(open('work/clips.json'))}
BEATS = json.load(open('work/beats.json'))

def snap(t):
    if t == 0: return 0.0
    i = bisect.bisect_left(BEATS, t)
    best = min((b for b in BEATS[max(0, i - 1):i + 1]), key=lambda b: abs(b - t), default=t)
    return best if abs(best - t) <= 0.26 else t

# timeline in frames
starts = [round(snap(s[1]) * FPS) for s in SHOTS] + [round(DUR * FPS)]
TL = []
for k, s in enumerate(SHOTS):
    f0, f1 = starts[k], starts[k + 1]
    TL.append(dict(id=s[0], f0=f0, f1=f1, a=s[2], b=s[3], zone=s[4], grade=s[5]))

GRADE = {
    'now': "eq=contrast=1.03:saturation=1.06",
    'then': "eq=contrast=0.97:saturation=0.86:gamma=1.02,colorbalance=rs=0.05:gs=0.02:bs=-0.06:rh=0.04:bh=-0.04,vignette=PI/5",
    'apart': "eq=saturation=0.9:contrast=1.02,colorbalance=rs=-0.02:bs=0.05,vignette=PI/5",
}

def cut(sh):
    out = f"work/seg/{sh['id']}.mp4"
    d = (sh['f1'] - sh['f0']) / FPS
    clip = CLIPS[sh['id']]
    a, b = sh['a'], min(sh['b'], clip['dur'] - 0.05)
    w = b - a
    # keep motion natural: speed between 0.62x and 1.35x; widen the window inside the clip if needed
    if w / d < 0.62:
        need = d * 0.62 - w
        b = min(clip['dur'] - 0.05, b + need); a = max(0, a - max(0, need - (b - sh['b'])))
        w = b - a
    if w / d > 1.35:
        b = a + d * 1.35; w = b - a
    slow = d / w
    vf = (f"setpts={slow:.5f}*(PTS-STARTPTS),fps={FPS},scale={W}:{H}:flags=lanczos,"
          f"{GRADE[sh['grade']]},format=yuv420p")
    if slow > 1.12:  # blend frames so slowed motion stays smooth
        vf = vf.replace(f"fps={FPS}", f"minterpolate=fps={FPS}:mi_mode=blend")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{a:.3f}', '-t', f'{w + 0.2:.3f}', '-i', clip['path'],
                    '-vf', vf, '-frames:v', str(sh['f1'] - sh['f0']), '-an', '-c:v', 'libx264', '-crf', '14',
                    '-preset', 'fast', '-r', str(FPS), out], check=True)
    n = int(subprocess.check_output(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                                     '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', out]))
    return sh['id'], n, sh['f1'] - sh['f0'], round(slow, 2)

def build_base():
    os.makedirs('work/seg', exist_ok=True)
    with ThreadPoolExecutor(6) as ex:
        for r in ex.map(cut, TL):
            flag = '' if r[1] == r[2] else '  <-- frame count mismatch'
            print(*r, flag)
    with open('work/seg/list.txt', 'w') as f:
        for sh in TL: f.write(f"file '{sh['id']}.mp4'\n")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', 'work/seg/list.txt',
                    '-c', 'copy', 'work/base.mp4'], check=True)

# ---------------- lyrics ----------------
WORDS = json.load(open('work/words.json'))
LINES = {}
for w in WORDS: LINES.setdefault(w['l'], []).append(w)
LINES = [LINES[k] for k in sorted(LINES)]
for i, ln in enumerate(LINES):
    nxt = LINES[i + 1][0]['s'] if i + 1 < len(LINES) else 1e9
    ln_end = min(ln[-1]['e'] + 1.6, nxt - 0.12)
    for w in ln: w['end'] = ln_end

FONT = 'fonts/RockSalt-Regular.ttf'
FILL, EDGE = (255, 224, 72), (120, 70, 0)
_fcache = {}
def font(sz):
    if sz not in _fcache: _fcache[sz] = ImageFont.truetype(FONT, sz)
    return _fcache[sz]

def word_img(text, sz):
    """yellow hand-lettered word on transparent bg, with a soft dark halo for legibility"""
    key = (text, sz)
    if key in _wcache: return _wcache[key]
    f = font(sz); text = text.upper().strip(',')
    bb = f.getbbox(text, stroke_width=4)
    pad = 30
    w, h = bb[2] - bb[0] + pad * 2, bb[3] - bb[1] + pad * 2
    halo = Image.new('L', (w, h), 0)
    ImageDraw.Draw(halo).text((pad - bb[0], pad - bb[1]), text, font=f, fill=255, stroke_width=9, stroke_fill=255)
    halo = halo.filter(ImageFilter.GaussianBlur(11))
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    im.putalpha(halo.point(lambda v: int(v * 0.62)))
    d = ImageDraw.Draw(im)
    d.text((pad - bb[0], pad - bb[1]), text, font=f, fill=FILL + (255,), stroke_width=2, stroke_fill=EDGE + (255,))
    # second, thinner pass: a lighter core like brush-pen letters
    d.text((pad - bb[0], pad - bb[1] - 1), text, font=f, fill=(255, 236, 150, 120))
    arr = np.asarray(im).astype(np.float32) / 255.0
    _wcache[key] = (arr, pad)
    return _wcache[key]
_wcache = {}

def layout(words, zone):
    """return list of (word, x, y) top-left for the words of a line in a zone"""
    cx, cy, mode = zone
    n = len(words)
    if mode == 's':
        sz = 74 if n <= 4 else 64 if n <= 5 else 56
        lh = sz * 1.32
        imgs = [word_img(w['w'], sz) for w in words]
        total = lh * n
        y0 = cy * H - total / 2
        y0 = max(70, min(H - 90 - total, y0))
        out = []
        for i, (arr, pad) in enumerate(imgs):
            ww = arr.shape[1]
            x = cx * W - ww / 2
            x = max(40 - pad, min(W - 40 + pad - ww, x))
            out.append((arr, x, y0 + i * lh - pad))
        return out
    # rows: break into rows of max ~3 words, centred
    sz = 66
    imgs = [word_img(w['w'], sz) for w in words]
    per = 3 if n > 4 else n
    rows = [list(range(i, min(n, i + per))) for i in range(0, n, per)]
    lh = sz * 1.32
    y0 = max(50, cy * H - lh * len(rows) / 2)
    out = [None] * n
    gap = 30
    for r, idx in enumerate(rows):
        widths = [imgs[i][0].shape[1] - 2 * imgs[i][1] for i in idx]
        tw = sum(widths) + gap * (len(idx) - 1)
        x = cx * W - tw / 2
        for i, wd in zip(idx, widths):
            arr, pad = imgs[i]
            out[i] = (arr, x - pad, y0 + r * lh - pad)
            x += wd + gap
    return out

def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3

def shot_at(f):
    for sh in TL:
        if sh['f0'] <= f < sh['f1']: return sh
    return TL[-1]

def composite(frame, f):
    t = f / FPS
    sh = shot_at(f)
    if not sh['zone']: return
    for ln in LINES:
        if not (ln[0]['s'] - 0.2 <= t <= ln[0]['end'] + 0.35): continue
        placed = layout(ln, sh['zone'])
        out_a = 1.0 - ease((t - ln[0]['end']) / 0.35) if t > ln[0]['end'] else 1.0
        for w, (arr, x, y) in zip(ln, placed):
            p = (t - (w['s'] - 0.06)) / 0.22
            if p <= 0: continue
            a = ease(p) * out_a
            if a <= 0.01: continue
            y = y + (1 - ease(p)) * 14
            blit(frame, arr, int(round(x)), int(round(y)), a)

def blit(frame, arr, x, y, alpha):
    h, w = arr.shape[:2]
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    src = arr[y0 - y:y1 - y, x0 - x:x1 - x]
    a = src[..., 3:4] * alpha
    dst = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (dst * (1 - a) + src[..., :3] * 255 * a).astype(np.uint8)

rng = np.random.default_rng(7)
GRAIN = [np.repeat(np.repeat(rng.normal(0, 1, (H // 2, W // 2)), 2, 0), 2, 1)[..., None].astype(np.float32) for _ in range(8)]

def finish(frame, f):
    t = f / FPS
    sh = shot_at(f)
    amp = 5.5 if sh['grade'] == 'then' else 3.5
    out = frame.astype(np.float32)
    out += GRAIN[f % 8] * amp
    # fades: in from black, out to black at the very end
    k = 1.0
    if t < 1.2: k = ease(t / 1.2)
    if t > DUR - 3.0: k = min(k, max(0.0, (DUR - t) / 3.0))
    out *= k
    np.clip(out, 0, 255, out=out)
    return out.astype(np.uint8)

def render(a=0.0, b=None, out='final.mp4'):
    b = DUR if b is None else b
    fa, fb = int(a * FPS), int(b * FPS)
    dec = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{a}', '-i', 'work/base.mp4', '-frames:v', str(fb - fa),
                            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                            '-r', str(FPS), '-i', '-', '-ss', f'{a}', '-t', f'{b - a}', '-i', SONG,
                            '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium',
                            '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart', out],
                           stdin=subprocess.PIPE)
    n = W * H * 3
    for f in range(fa, fb):
        buf = dec.stdout.read(n)
        if len(buf) < n: break
        fr = np.frombuffer(buf, np.uint8).reshape(H, W, 3).copy()
        composite(fr, f)
        enc.stdin.write(finish(fr, f).tobytes())
        if f % 600 == 0: print('frame', f, '/', fb, flush=True)
    enc.stdin.close(); enc.wait(); dec.wait()

if __name__ == '__main__':
    if '--only-lyrics' not in sys.argv: build_base()
    if '--preview' in sys.argv:
        i = sys.argv.index('--preview'); a, b = float(sys.argv[i + 1]), float(sys.argv[i + 2])
        render(a, b, f'work/preview_{int(a)}.mp4')
    elif '--stills' in sys.argv:
        pass
    elif '--chunk' in sys.argv:
        i = sys.argv.index('--chunk'); k, n = int(sys.argv[i + 1]), int(sys.argv[i + 2])
        step = DUR / n
        render(round(k * step * FPS) / FPS, round(min(DUR, (k + 1) * step) * FPS) / FPS, f'work/chunk{k}.mp4')
    else:
        render()
