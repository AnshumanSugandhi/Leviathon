"""Sound effects made in code, placed on the frames where the picture's actions land. Nothing is downloaded.

  python sound_kit.py --hits hits.json --out sfx.wav [--tone wind|room|night|none] [--seed 7] [--gain 0]
  python sound_kit.py --one impact --out impact.wav
  python sound_kit.py --list

hits.json:  a plain list of hits, or {"fps": 30, "frames": 150, "hits": [...]}; "frame_start": 1 (Blender) is subtracted.
            {"fps": 30, "frames": 150, "hits": [{"frame": 42, "name": "land"}, {"frame": 96, "name": "whoosh pass", "gain": -4}]}
A hit's name chooses its sound by keyword (see --list); words in brackets decide first, as in "boat lands (splash)";
"sound": "impact" chooses directly; "gain" is in dB.
Placement: impact, tick, shimmer and splash START on the frame; the whoosh has its PEAK on the frame; the riser ENDS on the frame.
Output: 48 kHz stereo 16-bit WAV as long as the video, peaks under -1 dB.  Needs numpy only."""
import argparse, json, pathlib, sys, wave

try:
    import numpy as np
except ImportError:
    sys.exit('This script needs numpy:  pip install numpy')

SR = 48000

KEYWORDS = [
    ('impact',  ['land', 'hit', 'impact', 'drop', 'slam', 'thud', 'stomp', 'bump', 'boom', 'punch', 'crash']),
    ('whoosh',  ['whoosh', 'takeoff', 'take-off', 'launch', 'pass', 'move', 'swing', 'swipe', 'fly', 'dash', 'jump', 'throw', 'cut', 'camera', 'slide', 'turn']),
    ('tick',    ['pop', 'tick', 'tap', 'click', 'blink', 'appear', 'snap', 'type', 'step']),
    ('shimmer', ['reveal', 'shine', 'sparkle', 'glow', 'magic', 'light', 'logo', 'shimmer', 'title', 'chime', 'bell', 'lamp']),
    ('riser',   ['rise', 'riser', 'build', 'charge', 'anticip', 'windup', 'wind-up']),
    ('splash',  ['splash', 'water', 'ripple', 'drip', 'wave']),
]


def env_exp(n, decay):                      # 1 -> 0, `decay` seconds to fall to about a third
    return np.exp(-np.arange(n) / (decay * SR))


def fade(x, a=0.005, b=0.01):
    na, nb = min(len(x) // 2, int(a * SR)), min(len(x) // 2, int(b * SR))
    x = x.copy()
    if na: x[:na] *= np.linspace(0, 1, na)
    if nb: x[-nb:] *= np.linspace(1, 0, nb)
    return x


def shaped_noise(rng, n, lo, hi, tilt=0.0):
    """noise kept between lo and hi Hz (soft edges); tilt < 0 makes it darker"""
    X = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR) + 1e-6
    g = 1 / (1 + (lo / f) ** 4) / (1 + (f / hi) ** 4) * (f / 1000.0) ** tilt
    y = np.fft.irfft(X * g, n)
    return y / (np.abs(y).max() + 1e-9)


def swept_noise(rng, n, f0, f1, width=0.6):
    """noise through a band that glides from f0 to f1 Hz: overlapping windows, each filtered around its own centre"""
    blk, hop = 2048, 512
    src = rng.standard_normal(n + blk)
    out = np.zeros(n + blk)
    win = np.hanning(blk)
    f = np.fft.rfftfreq(blk, 1 / SR) + 1e-6
    for s in range(0, n, hop):
        t = s / max(1, n)
        fc = f0 * (f1 / f0) ** t
        g = np.exp(-0.5 * (np.log2(f / fc) / width) ** 2)
        out[s:s + blk] += np.fft.irfft(np.fft.rfft(src[s:s + blk] * win) * g, blk) * win
    out = out[:n]
    return out / (np.abs(out).max() + 1e-9)


def s_impact(rng):
    n = int(0.55 * SR); t = np.arange(n) / SR
    f = 46 + 95 * np.exp(-t / 0.035)                                     # the pitch falls from about 140 to 46 Hz
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(n, 0.13)
    knock = shaped_noise(rng, n, 150, 2500, -0.6) * env_exp(n, 0.018) * 0.5
    air = shaped_noise(rng, n, 60, 600, -1.0) * env_exp(n, 0.16) * 0.25
    return fade(body * 0.95 + knock + air, 0.001, 0.05), 0.0             # (samples, seconds from its start to its hit point)


def s_whoosh(rng):
    n = int(0.62 * SR); t = np.arange(n) / n
    peak = 0.58
    amp = np.where(t < peak, (t / peak) ** 2.2, ((1 - t) / (1 - peak)) ** 1.6)
    y = swept_noise(rng, n, 350, 3800, 0.7) * amp
    return fade(y, 0.01, 0.03) * 0.8, peak * n / SR


def s_tick(rng):
    n = int(0.09 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * 1900 * t) * env_exp(n, 0.012) * 0.7 + np.sin(2 * np.pi * 3100 * t) * env_exp(n, 0.006) * 0.3
    y += shaped_noise(rng, n, 2000, 9000) * env_exp(n, 0.003) * 0.35
    return fade(y, 0.0005, 0.01) * 0.6, 0.0


def s_shimmer(rng):
    n = int(1.1 * SR); t = np.arange(n) / SR
    y = np.zeros(n)
    for k, f in enumerate([2093, 2637, 3136, 3951, 4186, 5274]):         # a bright stack of bell-like partials
        start = int((0.03 * k + rng.uniform(0, 0.02)) * SR)
        m = n - start
        y[start:] += np.sin(2 * np.pi * f * t[:m] + rng.uniform(0, 6.28)) * env_exp(m, 0.22 - 0.02 * k) / (1 + 0.35 * k)
    y += shaped_noise(rng, n, 6000, 14000) * env_exp(n, 0.25) * 0.15
    return fade(y / (np.abs(y).max() + 1e-9), 0.003, 0.2) * 0.45, 0.0


def s_riser(rng):
    n = int(1.3 * SR); t = np.arange(n) / n
    y = swept_noise(rng, n, 250, 6000, 0.55) * t ** 2.4
    tone = np.sin(2 * np.pi * np.cumsum(180 * (4.5 ** t)) / SR) * t ** 3 * 0.25
    return fade(y * 0.8 + tone, 0.05, 0.012) * 0.7, n / SR               # it ends on the frame


def s_splash(rng):
    n = int(0.6 * SR)
    y = shaped_noise(rng, n, 900, 9000, -0.2) * env_exp(n, 0.11)
    y[:int(0.012 * SR)] *= np.linspace(0, 1, int(0.012 * SR))
    t = np.arange(n) / SR
    for _ in range(5):                                                   # a few small bubbles after the splash
        s = int(rng.uniform(0.06, 0.4) * SR); m = min(n - s, int(0.05 * SR)); f0 = rng.uniform(500, 1400)
        y[s:s + m] += np.sin(2 * np.pi * np.cumsum(f0 * (1 + 6 * t[:m])) / SR) * env_exp(m, 0.012) * 0.3
    return fade(y / (np.abs(y).max() + 1e-9), 0.002, 0.08) * 0.6, 0.0


SOUNDS = dict(impact=s_impact, whoosh=s_whoosh, tick=s_tick, shimmer=s_shimmer, riser=s_riser, splash=s_splash)


def tone(kind, n, rng):
    """the sound of the place, very quiet, the whole length"""
    if kind == 'none' or n <= 0:
        return np.zeros((max(n, 0), 2))
    lo, hi, tilt, level = dict(wind=(80, 1400, -0.9, 0.05), room=(40, 400, -1.4, 0.03), night=(60, 900, -1.1, 0.035))[kind]
    t = np.arange(n) / SR
    chans = []
    for c in range(2):
        y = shaped_noise(rng, n, lo, hi, tilt)
        lfo = 0.65 + 0.35 * np.sin(2 * np.pi * (0.11 + 0.04 * c) * t + rng.uniform(0, 6.28)) * np.sin(2 * np.pi * 0.037 * t + c)
        chans.append(y * lfo * level)
    out = np.stack(chans, 1)
    r = min(n // 2, int(0.4 * SR))
    out[:r] *= np.linspace(0, 1, r)[:, None]; out[-r:] *= np.linspace(1, 0, r)[:, None]
    return out


def pick(name, explicit=None):
    if explicit:
        if explicit not in SOUNDS:
            sys.exit(f'Unknown sound "{explicit}". Sounds: {", ".join(SOUNDS)}')
        return explicit
    low = str(name).lower()
    inside = low[low.find('(') + 1:low.rfind(')')] if '(' in low and ')' in low else ''
    for text in (inside, low):                 # words in brackets decide first: "boat lands (splash)" is a splash
        if not text:
            continue
        for sound in SOUNDS:
            if sound in text:
                return sound
        for sound, words in KEYWORDS:
            if any(w in text for w in words):
                return sound
    return 'tick'


def write_wav(path, x):
    peak = float(np.abs(x).max())
    if peak > 0.89:
        x = x * (0.89 / peak)                                            # keep peaks under -1 dB
    pcm = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    return min(peak, 0.89)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--hits'); ap.add_argument('--out')
    ap.add_argument('--one', help='write a single sound: ' + ', '.join(SOUNDS))
    ap.add_argument('--tone', default='room', choices=['wind', 'room', 'night', 'none'])
    ap.add_argument('--fps', type=float); ap.add_argument('--frames', type=int)
    ap.add_argument('--seed', type=int, default=7); ap.add_argument('--gain', type=float, default=0.0, help='dB on all effects')
    ap.add_argument('--list', action='store_true'); ap.add_argument('--force', action='store_true')
    a = ap.parse_args()

    if a.list:
        print('sound     placed with      chosen by a hit name containing')
        how = dict(impact='start on frame', tick='start on frame', shimmer='start on frame', splash='start on frame',
                   whoosh='PEAK on frame', riser='END on frame')
        for s, words in KEYWORDS:
            print(f'  {s:8s} {how[s]:16s} {", ".join(words)}')
        print('  (any other name gives a tick; add "sound": "<name>" to a hit to choose directly)')
        return
    if not a.out:
        sys.exit('Give --out file.wav')
    out_path = pathlib.Path(a.out)
    if out_path.exists() and not a.force:
        sys.exit(f'{out_path} exists. Choose another name or add --force.')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)

    if a.one:
        y, _ = SOUNDS[pick('', a.one)](rng)
        write_wav(out_path, np.stack([y, y], 1))
        print(f'wrote {out_path} ({len(y) / SR:.2f} s)')
        return
    if not a.hits:
        sys.exit('Give --hits hits.json (or --one <sound>, or --list)')
    data = json.loads(pathlib.Path(a.hits).read_text(encoding='utf-8'))
    hits = data['hits'] if isinstance(data, dict) else data
    fps = a.fps or (data.get('fps') if isinstance(data, dict) else None) or 30.0
    frames = a.frames or (data.get('frames') if isinstance(data, dict) else None) or int(max(h['frame'] for h in hits) + fps * 2)
    first = int(data.get('frame_start', 0)) if isinstance(data, dict) else 0      # Blender counts frames from 1
    if first:
        hits = [dict(h, frame=h['frame'] - first) for h in hits]
        if not a.frames and isinstance(data, dict) and 'frame_end' in data:
            frames = int(data['frame_end']) - first + 1
    n = int(round(frames / fps * SR))
    mix = tone(a.tone, n, rng)
    print(f'{len(hits)} hits, {frames} frames at {fps:g} fps = {n / SR:.2f} s, tone: {a.tone}')
    for h in hits:
        sound = pick(h.get('name', ''), h.get('sound'))
        y, lead = SOUNDS[sound](np.random.default_rng(a.seed + int(h['frame']) * 31))
        y = y * 10 ** ((a.gain + float(h.get('gain', 0))) / 20)
        start = int(round(h['frame'] / fps * SR - lead * SR))
        pan = float(h.get('pan', rng.uniform(-0.25, 0.25)))               # -1 left .. 1 right
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        s0, s1 = max(0, start), min(n, start + len(y))
        if s1 > s0:
            seg = y[s0 - start:s1 - start]
            if s0 > start: seg = fade(seg, 0.005, 0.0)                    # it began before frame 0
            if s1 < start + len(y): seg = fade(seg, 0.0, 0.01)            # it runs past the end
            mix[s0:s1, 0] += seg * l * 1.414; mix[s0:s1, 1] += seg * r * 1.414
        print(f"  frame {h['frame']:>6}  {str(h.get('name', ''))[:28]:28s} -> {sound:8s} at {max(0, start) / SR:6.3f} s")
    peak = write_wav(out_path, mix)
    print(f'wrote {out_path}   peak {20 * np.log10(peak + 1e-9):.1f} dB')


if __name__ == '__main__':
    main()
