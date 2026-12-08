"""Where are the real hits of a sound track?  Lists them in seconds and in video frames, and can compare them with the
frames where the picture's actions land.

  python music_hits.py music.mp3 --fps 30
  python music_hits.py music.mp3 --fps 30 --actions hits.json [--offset 0.0]     # each action against its nearest hit
  python music_hits.py final.mp4 --fps 30 --actions hits.json --band full        # check a finished video's sound against its actions

--band low   (default) the bass and kick, below 150 Hz: what the body feels as "the hit"
--band full  everything: use it for effects tracks and finished mixes
--band high  above 4 kHz: hats, clicks, ticks
--offset     where the track starts in the video, in seconds (0 when the music starts on frame 0)

Why measure: a track's hits are often syncopated and do not sit on the beats of its nominal tempo. Actions placed on a counted
beat grid land a few frames after the boom. Put each visible accent within one frame of a measured hit.
Needs ffmpeg and numpy."""
import argparse, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
from _av import audio

SR = 24000           # 2 ms is a whole number of samples at this rate (48), so times do not drift over a long track
HOP = 0.002          # the envelope is sampled every 2 ms


def band_filter(x, band):
    if band == 'full':
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    if band == 'low':
        g = 1 / (1 + (f / 150.0) ** 8)                # steep low-pass at 150 Hz
    else:
        g = 1 - 1 / (1 + (f / 4000.0) ** 8)           # steep high-pass at 4 kHz
    return np.fft.irfft(X * g, len(x)).astype(np.float32)


def envelope_db(x, win=0.008):
    """level in dB, one value every HOP seconds (RMS over `win`)"""
    n, hop = max(1, int(win * SR)), int(HOP * SR)
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    idx = np.arange(0, len(x) - n, hop)
    rms = np.sqrt((c[idx + n] - c[idx]) / n + 1e-12)
    return 20 * np.log10(rms + 1e-9), win / 2      # the window's centre is win/2 after its start


def find_hits(x, band='low', min_gap=0.09, min_rise=6.0, floor_db=30.0):
    """[(seconds, attack_dB, level_dB)]: where each attack begins to climb.
    Two passes. A slow envelope finds the attacks (in the bass a window shorter than one cycle of the lowest note follows
    the wave itself, and every cycle looks like a hit). A fast envelope then places each attack: the start of its steepest
    8 ms, which is what the ear takes as the hit."""
    if len(x) < SR // 10:
        return []
    y = band_filter(x, band)
    slow_win = 0.030 if band == 'low' else 0.010
    env, _ = envelope_db(y, slow_win)
    span = int((0.024 if band == 'low' else 0.016) / HOP)
    rise = np.zeros_like(env)
    rise[span:-span] = env[2 * span:] - env[:-2 * span]
    top = float(np.percentile(env, 99.5))
    look = int(0.06 / HOP)
    gap = int(min_gap / HOP)
    taken = np.zeros(len(env), dtype=bool)
    coarse = []
    for i in np.argsort(rise)[::-1]:
        if rise[i] < min_rise:
            break
        if taken[i]:
            continue
        taken[max(0, i - gap):i + gap + 1] = True
        after = float(env[i:i + look].max())
        if after >= top - floor_db:                              # quieter attacks are not felt as hits
            coarse.append((i, float(rise[i]), after))
    # the fast envelope: RMS over 6 ms every HOP, in dB, then its running maximum over the last 24 ms, which removes the
    # dips a held bass note makes inside each of its cycles and leaves the attacks
    n, hop = int(0.006 * SR), int(HOP * SR)
    c = np.concatenate([[0.0], np.cumsum(y.astype(np.float64) ** 2)])
    idx = np.arange(0, len(y) - n, hop)
    fast = 20 * np.log10(np.sqrt((c[idx + n] - c[idx]) / n + 1e-12) + 1e-9)       # fast[k] is the level at k*HOP + 3 ms
    hold = int(0.024 / HOP)
    pad = np.concatenate([np.full(hold, fast[0]), fast])
    held = np.max(np.lib.stride_tricks.sliding_window_view(pad, hold + 1), axis=1)   # held[k] = max(fast[k-hold .. k])
    step = 4                                                     # 8 ms
    hits = []
    for i, r, after in coarse:
        t_c = i * HOP + slow_win / 2                             # where the slow envelope put it
        k0 = max(0, int((t_c - 0.11) / HOP)); k1 = min(len(held) - step - 1, int((t_c + 0.03) / HOP))
        if k1 <= k0:
            continue
        climb = held[k0 + step:k1 + step] - held[k0:k1]          # dB gained in 8 ms
        k = k0 + int(np.argmax(climb))                           # the steepest 8 ms of the attack; the hit is where it starts
        hits.append((k * HOP + 0.003, r, after))
    hits.sort()
    out = []
    for h in hits:                                               # two coarse attacks can land on one real attack
        if out and h[0] - out[-1][0] < min_gap / 2:
            if h[1] > out[-1][1]:
                out[-1] = h
        else:
            out.append(h)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--fps', type=float, default=30.0)
    ap.add_argument('--band', choices=['low', 'full', 'high'], default='low')
    ap.add_argument('--actions', help='hits file: {"hits": [{"frame": 42, "name": "land"}, ...]} or a plain list')
    ap.add_argument('--offset', type=float, default=0.0, help='where the track starts in the video, seconds')
    ap.add_argument('--min-rise', type=float, default=6.0, help='how sharp an attack must be, in dB (default 6)')
    ap.add_argument('--json', help='also write the hits to this file')
    ap.add_argument('--top', type=int, default=0, help='print only the N sharpest hits')
    a = ap.parse_args()

    x = audio(a.file, SR)
    if len(x) == 0:
        sys.exit(f'{a.file} has no sound.')
    hits = find_hits(x, a.band, min_rise=a.min_rise)
    if not hits:
        sys.exit('No clear hits found. Try --band full or a lower --min-rise.')
    loud = max(h[2] for h in hits)
    rows = [dict(seconds=round(t + a.offset, 3), frame=round((t + a.offset) * a.fps, 1), sharpness_db=round(s, 1),
                 level_db=round(l - loud, 1)) for t, s, l in hits]
    strongest = max(rows, key=lambda r: (r['level_db'], r['sharpness_db']))

    show = sorted(rows, key=lambda r: -r['sharpness_db'])[:a.top] if a.top else rows
    show = sorted(show, key=lambda r: r['seconds'])
    print(f'{len(rows)} hits in the {a.band} band of {pathlib.Path(a.file).name} ({len(x) / SR:.2f} s), at {a.fps:g} fps'
          + (f', track starts at {a.offset:g} s' if a.offset else ''))
    print('  seconds    frame   level dB (0 = loudest hit)   attack dB')
    for r in show:
        mark = '   <- loudest' if r is strongest else ''
        print(f"  {r['seconds']:7.3f}  {r['frame']:7.1f}   {r['level_db']:6.1f}                      {r['sharpness_db']:5.1f}{mark}")
    gaps = np.diff([r['seconds'] for r in rows])
    if len(gaps) > 3:
        print(f'  typical gap between hits: {float(np.median(gaps)):.3f} s ({float(np.median(gaps)) * a.fps:.1f} frames)')

    out = dict(file=str(a.file), fps=a.fps, band=a.band, offset=a.offset, hits=rows)
    if a.actions:
        data = json.loads(pathlib.Path(a.actions).read_text(encoding='utf-8'))
        acts = data['hits'] if isinstance(data, dict) else data
        frames = np.array([r['frame'] for r in rows])
        print('\n  action                       frame   nearest hit   apart (frames)')
        cmp_rows, late = [], 0
        for act in acts:
            f = float(act['frame'])
            k = int(np.argmin(np.abs(frames - f)))
            d = frames[k] - f
            ok = abs(d) <= 1.0
            late += 0 if ok else 1
            note = '' if ok else ('   move the action %+.0f frames, or the sound %+.0f' % (round(d), -round(d)))
            print(f"  {str(act.get('name', ''))[:26]:26s} {f:7.1f}   {frames[k]:9.1f}   {d:+6.1f}{note}")
            cmp_rows.append(dict(name=act.get('name', ''), frame=f, nearest_hit=float(frames[k]), apart=round(float(d), 1), ok=ok))
        print(f'\n  {len(acts) - late} of {len(acts)} actions are within one frame of a hit.')
        out['actions'] = cmp_rows
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1), encoding='utf-8')
        print('wrote', a.json)


if __name__ == '__main__':
    main()
