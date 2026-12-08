"""Checks a finished animation before it is delivered. It finds what is broken; it cannot tell whether the animation is good.

  python check_animation.py final.mp4 --out check/ [--hits hits.json] [--expect 1080x1920] [--sheet 20]

Writes report.txt, report.json and sheet.jpg (a contact sheet) in --out, prints the report, and exits with code 1 on a hard
failure: blank frames, a video that never moves, or a size different from --expect.

What it reports
  blank frames      black, white or one flat colour: a failed render or a missing layer (three in a row or more fail the check)
  flashes           a single frame unlike both neighbours: a one-frame glitch
  frozen stretches  no change at all for a quarter of a second or more: dead air
  low motion        almost no change for a second or more: a hold that may be too long
  cuts              where the shots change, and each shot's length
  look hints        tonal range (LIGHT) and how much of the frame is perfectly flat fill (TEXTURE), on sampled frames
  sound             present or not, loudness, peak, clipping, silence at the start or the end, long silent stretches
  hits              with --hits: each action's frame against the nearest attack in the sound
Needs ffmpeg, numpy and Pillow."""
import argparse, json, pathlib, re, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
from _av import probe, gray_frames, rgb_frame, audio, runs, find_cuts


def fmt_runs(rs, fps):
    return ', '.join(f'f{a}-{b} ({(b - a + 1) / fps:.2f} s)' for a, b in rs[:12]) + (f' and {len(rs) - 12} more' if len(rs) > 12 else '')


def look_hints(path, info, frames):
    """tonal range and flat-fill share on a few frames at 540 px"""
    rows = []
    for n in frames:
        img = rgb_frame(path, info, n, 540)
        if img is None:
            continue
        a = np.asarray(img).astype(np.float32)
        luma = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        p2, p98 = np.percentile(luma, [2, 98])
        b = 12
        h, w = (luma.shape[0] // b) * b, (luma.shape[1] // b) * b
        blocks = luma[:h, :w].reshape(h // b, b, w // b, b).std(axis=(1, 3))
        mx, mn = a.max(2), a.min(2)
        sat = float(((mx - mn) / (mx + 1e-6)).mean())
        rows.append(dict(frame=int(n), tonal_range=round(float(p98 - p2), 1), flat_fill=round(float((blocks < 0.6).mean()), 3),
                         saturation=round(sat, 3)))
    return rows


def sound_report(path, fps, hits_file, lines, problems):
    sr = 24000
    full = audio(path, 48000, mono=False)             # every channel at full rate: for the peak and clipping
    x = audio(path, sr)
    rep = dict(present=len(x) > 0)
    if len(x) == 0:
        lines.append('SOUND      none. The SOUND cue is missing: add at least room tone and effects on the actions.')
        problems.append('no sound')
        return rep
    peak = float(np.abs(full).max())
    rep['peak_db'] = round(20 * np.log10(peak + 1e-9), 1)
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-vn', '-af', 'ebur128', '-f', 'null', '-'],
                       capture_output=True, text=True, errors='replace')
    m = re.findall(r'I:\s*(-?[\d.]+)\s*LUFS', r.stderr)
    if m:
        rep['loudness_lufs'] = float(m[-1])
    win = int(0.05 * sr)
    k = len(x) // win
    rms = 20 * np.log10(np.sqrt((x[:k * win].reshape(k, win) ** 2).mean(1)) + 1e-9)
    quiet = rms < -60
    rep['silent_start_s'] = round(float(np.argmax(~quiet)) * 0.05, 2) if (~quiet).any() else round(len(x) / sr, 2)
    rep['silent_end_s'] = round(float(np.argmax(~quiet[::-1])) * 0.05, 2) if (~quiet).any() else 0.0
    gaps = [(a * 0.05, (b + 1) * 0.05) for a, b in runs(quiet, 20) if a > 0 and b < k - 1]
    rep['silent_stretches'] = [[round(a, 2), round(b, 2)] for a, b in gaps]
    rep['clipped_samples'] = int((np.abs(full) >= 0.999).sum())
    lines.append(f"SOUND      present, loudness {rep.get('loudness_lufs', '?')} LUFS (about -14 is the usual target), peak {rep['peak_db']} dB")
    if rep['clipped_samples'] > 20:
        lines.append(f"           ! {rep['clipped_samples']} clipped samples: lower the mix"); problems.append('sound clips')
    if rep['silent_start_s'] > 0.3:
        lines.append(f"           ! silent for the first {rep['silent_start_s']} s: start the sound on frame 0"); problems.append('silent start')
    if rep['silent_end_s'] > 0.5:
        lines.append(f"           ! silent for the last {rep['silent_end_s']} s")
    if gaps:
        lines.append('           ! silent stretches: ' + ', '.join(f'{a:.2f}-{b:.2f} s' for a, b in gaps[:8]))
    if hits_file:
        from music_hits import find_hits
        data = json.loads(pathlib.Path(hits_file).read_text(encoding='utf-8'))
        acts = data['hits'] if isinstance(data, dict) else data
        found = np.array([t * fps for t, _, _ in find_hits(x, 'full', min_rise=5.0)])
        rows, off = [], 0
        for act in acts:
            f = float(act['frame'])
            d = float(found[np.argmin(np.abs(found - f))] - f) if len(found) else float('nan')
            ok = abs(d) <= 1.5
            off += 0 if ok else 1
            rows.append(dict(name=act.get('name', ''), frame=f, sound_apart_frames=round(d, 1), ok=bool(ok)))
        rep['hits'] = rows
        lines.append(f'HITS       {len(acts) - off} of {len(acts)} actions have a sound attack within 1.5 frames')
        for r_ in rows:
            if not r_['ok']:
                lines.append(f"           ! f{r_['frame']:.0f} {r_['name']}: nearest attack is {r_['sound_apart_frames']:+.1f} frames away")
        lines.append('           (a whoosh peaks on its frame but starts earlier, and a riser ends on its frame: judge those by eye in the table)')
    return rep


def contact_sheet(path, info, frames, out, labels=None):
    from PIL import Image, ImageDraw
    tw = 216
    cols = 5 if info['width'] <= info['height'] else 4
    thumbs = [(n, rgb_frame(path, info, n, tw)) for n in frames]
    thumbs = [(n, t) for n, t in thumbs if t is not None]
    if not thumbs:
        return
    th = thumbs[0][1].height
    rows = (len(thumbs) + cols - 1) // cols
    pad, bar = 6, 18
    sheet = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + bar + pad) + pad), (24, 24, 28))
    d = ImageDraw.Draw(sheet)
    for i, (n, t) in enumerate(thumbs):
        x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + bar + pad)
        sheet.paste(t, (x, y + bar))
        d.text((x + 2, y + 3), f'f{n}  {n / info["fps"]:.2f}s' + (f'  {labels[n]}' if labels and n in labels else ''), fill=(235, 235, 235))
    sheet.save(out, quality=88)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('video'); ap.add_argument('--out', default=None)
    ap.add_argument('--hits'); ap.add_argument('--expect', help='the size it must have, for example 1080x1920')
    ap.add_argument('--sheet', type=int, default=20, help='frames on the contact sheet')
    a = ap.parse_args()
    path = pathlib.Path(a.video)
    if not path.exists():
        sys.exit(f'{path} does not exist.')
    out = pathlib.Path(a.out) if a.out else path.parent / (path.stem + '_check')
    out.mkdir(parents=True, exist_ok=True)
    info = probe(path)
    if not info['has_video']:
        sys.exit('No video stream in this file.')
    fps = info['fps']
    step = max(1, info['frames'] // 6000)                       # very long videos are sampled
    g = gray_frames(path, info, 96, step)
    n = len(g)
    lines, problems, hard = [], [], []
    lines.append(f"FILE       {path.name}: {info['width']}x{info['height']}, {fps:g} fps, {info['frames']} frames, {info['duration']:.2f} s"
                 + (f' (every {step}th frame read)' if step > 1 else ''))
    if a.expect and a.expect.lower() != f"{info['width']}x{info['height']}":
        hard.append(f"size is {info['width']}x{info['height']}, expected {a.expect}")
    if n < 2:
        sys.exit('Fewer than two frames could be read.')

    mean, std = g.mean((1, 2)), g.std((1, 2))
    blank = std < 1.5
    kinds = [('black' if mean[i] < 10 else 'white' if mean[i] > 245 else 'one flat colour') for i in np.where(blank)[0]]
    if blank.any():
        rs = runs(blank, 1)
        lines.append(f'BLANK      ! {int(blank.sum())} blank frames ({", ".join(sorted(set(kinds)))}): ' + fmt_runs([(r0 * step, r1 * step) for r0, r1 in rs], fps))
        if any(r1 - r0 + 1 >= 3 for r0, r1 in rs) or step > 1:
            hard.append('blank frames')
        else:
            lines.append('           one or two frames only: a wipe or a flash that fills the screen is fine, a failed frame is not. Look at them.')
            problems.append('a blank frame or two')
    else:
        lines.append('BLANK      none')

    d = np.zeros(n, dtype=np.float32)
    d[1:] = np.abs(g[1:] - g[:-1]).mean((1, 2))
    cuts = find_cuts(d)
    flashes = []
    for i in range(1, n - 1):
        if d[i] > 8 and d[i + 1] > 8 and float(np.abs(g[i + 1] - g[i - 1]).mean()) < 0.35 * min(d[i], d[i + 1]):
            flashes.append(i * step)
    cuts = [c for c in cuts if c * step not in flashes and (c - 1) * step not in flashes]
    lines.append('FLASHES    ' + (('! single frames unlike both neighbours: ' + ', '.join(f'f{f}' for f in flashes[:20])) if flashes else 'none'))
    if flashes: problems.append('flash frames')

    still = d < 0.03
    still[0] = still[1] if n > 1 else False
    frozen = runs(still, max(2, int(round(0.25 * fps / step))))
    share = float(still.mean())
    if share > 0.9:
        hard.append('the video never moves')
    lines.append('FROZEN     ' + (('! nothing changes at all: ' + fmt_runs([(r0 * step, r1 * step) for r0, r1 in frozen], fps)) if frozen else 'none'))
    if frozen: problems.append('frozen stretches (dead air)')
    slow = d < 0.25
    slow[0] = slow[1] if n > 1 else False
    low = [r for r in runs(slow, int(round(1.0 * fps / step))) if not any(r[0] >= f0 and r[1] <= f1 for f0, f1 in frozen)]
    lines.append('LOW MOTION ' + (('almost nothing changes: ' + fmt_runs([(r0 * step, r1 * step) for r0, r1 in low], fps) + '. Fine for a short hold; a long one needs a drifting camera or life in the air.') if low else 'none'))

    bounds = [0] + cuts + [n]
    shots = [(bounds[i] * step, bounds[i + 1] * step - 1) for i in range(len(bounds) - 1)]
    lens = [(b - a_ + 1) / fps for a_, b in shots]
    lines.append(f'CUTS       {len(cuts)} cuts, {len(shots)} shots, average shot {np.mean(lens):.2f} s (shortest {min(lens):.2f}, longest {max(lens):.2f})')
    lines.append('           cut frames: ' + (', '.join(f'f{c * step}' for c in cuts[:60]) or 'none') + (' ...' if len(cuts) > 60 else ''))
    lines.append(f'MOTION     average change per frame {float(d[1:].mean()):.2f} (0 = still, above 3 = busy), busiest f{int(np.argmax(d)) * step}')

    sample = sorted(set(int(round(x)) for x in np.linspace(0, info['frames'] - 1, 12)))
    hints = look_hints(path, info, sample)
    if hints:
        tr = float(np.median([h['tonal_range'] for h in hints])); ff = float(np.median([h['flat_fill'] for h in hints]))
        lines.append(f'LOOK HINTS tonal range {tr:.0f} of 255 (under about 110 on most frames often means flat light); '
                     f'{ff * 100:.0f}% of the frame is perfectly flat fill (over about 35% often means no texture)')
        lines.append('           these are hints. Look at the sheet before deciding.')
        if tr < 110: problems.append('narrow tonal range: check the LIGHT cue')
        if ff > 0.35: problems.append('large flat fills: check the TEXTURE cue')

    snd = sound_report(path, fps, a.hits, lines, problems)

    k = max(4, a.sheet)
    even = [int(round(x)) for x in np.linspace(0, info['frames'] - 1, k)]
    labels = {c * step: 'CUT' for c in cuts}
    labels.update({f: 'FLASH' for f in flashes})
    extra = [f for f in flashes[:6]] + [r0 * step for r0, _ in frozen[:4]]
    sheet_frames = sorted(set(even + extra))
    contact_sheet(path, info, sheet_frames, out / 'sheet.jpg', labels)

    lines.append('')
    if hard:
        lines.append('RESULT     FAILED: ' + '; '.join(hard))
    elif problems:
        lines.append('RESULT     look at: ' + '; '.join(problems))
    else:
        lines.append('RESULT     nothing broken was found. Now look at the sheet and the frames around each action.')
    text = '\n'.join(lines)
    print(text)
    (out / 'report.txt').write_text(text + '\n', encoding='utf-8')
    (out / 'report.json').write_text(json.dumps(dict(
        file=str(path), info=info, blank_frames=[int(i) * step for i in np.where(blank)[0]], flashes=flashes,
        frozen=[[r0 * step, r1 * step] for r0, r1 in frozen], low_motion=[[r0 * step, r1 * step] for r0, r1 in low],
        cuts=[c * step for c in cuts], shots=[list(s) for s in shots], look_hints=hints, sound=snd,
        problems=problems, failed=hard), indent=1), encoding='utf-8')
    print(f'\nwrote {out / "report.txt"}, {out / "report.json"}, {out / "sheet.jpg"}')
    sys.exit(1 if hard else 0)


if __name__ == '__main__':
    main()
