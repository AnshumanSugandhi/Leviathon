"""Studies a reference animation so its craft can be written into the score: shots and pace, motion, light and colour.

  python study_reference.py reference/inspiration/clip.mp4 --out reference/study
  python study_reference.py reference/inspiration/ --out reference/study        # a folder of screenshots

Writes study.json and sheet.jpg (one frame per shot with its number, length and main colours) and prints a summary read
cue by cue. The numbers describe the reference; look at the sheet to decide what to take from it.
Needs ffmpeg (for video), numpy and Pillow."""
import argparse, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
from _av import probe, gray_frames, rgb_frame, audio, find_cuts, palette

IMG = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}


def look(img):
    """brightness, tonal range, saturation, warmth, where the light sits, and the main colours of one frame"""
    a = np.asarray(img.convert('RGB')).astype(np.float32)
    luma = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    p2, p98 = np.percentile(luma, [2, 98])
    mx, mn = a.max(2), a.min(2)
    h, w = luma.shape
    left, right = float(luma[:, :w // 2].mean()), float(luma[:, w // 2:].mean())
    top, bottom = float(luma[:h // 2].mean()), float(luma[h // 2:].mean())
    centre = float(luma[h // 4:3 * h // 4, w // 4:3 * w // 4].mean())
    edge = float((luma.sum() - luma[h // 4:3 * h // 4, w // 4:3 * w // 4].sum()) / (h * w - (h // 2) * (w // 2) + 1e-6))
    side = 'left' if left > right * 1.08 else 'right' if right > left * 1.08 else 'even'
    return dict(brightness=round(float(luma.mean()), 1), tonal_range=round(float(p98 - p2), 1),
                saturation=round(float(((mx - mn) / (mx + 1e-6)).mean()), 3),
                warmth=round(float((a[..., 0] - a[..., 2]).mean()), 1),            # above 0 warm, below 0 cool
                brighter_side=side, brighter_half='top' if top > bottom * 1.08 else 'bottom' if bottom > top * 1.08 else 'even',
                vignette=round(centre - edge, 1), colours=palette(img, 5))


def sheet(items, out):
    """items: [(label, PIL image, colours)]"""
    from PIL import Image, ImageDraw
    tw = 216
    thumbs = [(l, im.resize((tw, max(1, im.height * tw // im.width))), c) for l, im, c in items]
    th = max(t.height for _, t, _ in thumbs)
    cols = 5 if th >= tw else 4
    pad, bar, sw = 6, 18, 14
    rows = (len(thumbs) + cols - 1) // cols
    s = Image.new('RGB', (cols * (tw + pad) + pad, rows * (th + bar + sw + pad) + pad), (24, 24, 28))
    d = ImageDraw.Draw(s)
    for i, (label, t, colours) in enumerate(thumbs):
        x, y = pad + (i % cols) * (tw + pad), pad + (i // cols) * (th + bar + sw + pad)
        d.text((x + 2, y + 3), label, fill=(235, 235, 235))
        s.paste(t, (x, y + bar))
        cx = x
        for hexc, share in colours:
            wpx = max(2, int(round(share * tw)))
            d.rectangle([cx, y + bar + th + 2, min(x + tw, cx + wpx) - 1, y + bar + th + sw - 1], fill=hexc)
            cx += wpx
    s.save(out, quality=88)


def words(study):
    """the study read cue by cue, in plain sentences"""
    shots = study['shots']
    med = lambda k: float(np.median([s[k] for s in shots]))
    out = []
    tr, sat, warm = med('tonal_range'), med('saturation'), med('warmth')
    sides = [s['brighter_side'] for s in shots if s['brighter_side'] != 'even']
    side = max(set(sides), key=sides.count) if sides else None
    out.append('LIGHT     ' + ('strong contrast, a directional light' if tr > 170 else 'medium contrast' if tr > 110 else 'low contrast, soft or flat light on purpose')
               + (f'; the frame is usually brighter on the {side}' if side else '; no clear side')
               + ('; warm' if warm > 12 else '; cool' if warm < -12 else '; neutral in temperature')
               + ('; edges darker than the centre (vignette)' if med('vignette') > 12 else ''))
    out.append('COLOUR    ' + ('very saturated' if sat > 0.5 else 'moderately saturated' if sat > 0.25 else 'muted')
               + '; main colours overall: ' + ', '.join(c for c, _ in study['colours'][:5]))
    if 'average_shot_s' in study:
        asl = study['average_shot_s']
        out.append(f"PACE      {len(shots)} shots, average {asl:.2f} s " + ('(a fast edit)' if asl < 1.5 else '(a normal pace)' if asl < 4 else '(calm: long shots must be held by the camera or by life in the scene)'))
        mo = med('motion')
        out.append('MOTION    ' + ('a lot of movement inside the shots' if mo > 3 else 'moderate movement' if mo > 1 else 'little movement inside the shots: this reference relies on light, texture and composition'))
    if study.get('sound'):
        s = study['sound']
        out.append(f"SOUND     {s['hits']} bass hits, typically {s['typical_gap_s']} s apart; {s['cuts_on_a_hit']} of {s['cuts']} cuts fall within 2 frames of a hit")
    out.append('TEXTURE, DEPTH, EFFECTS cannot be measured: look at the sheet (edges, grain, layers, blur, what is in the air).')
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('source', help='a video file or a folder of images'); ap.add_argument('--out', default=None)
    ap.add_argument('--max-shots', type=int, default=40, help='shots shown on the sheet')
    a = ap.parse_args()
    src = pathlib.Path(a.source)
    if not src.exists():
        sys.exit(f'{src} does not exist.')
    out = pathlib.Path(a.out) if a.out else (src if src.is_dir() else src.parent) / 'study'
    out.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    study, items = dict(source=str(src)), []

    if src.is_dir():
        files = sorted(p for p in src.iterdir() if p.suffix.lower() in IMG)
        if not files:
            sys.exit('No images in this folder.')
        study['kind'], study['shots'] = 'images', []
        for i, p in enumerate(files):
            im = Image.open(p).convert('RGB')
            L = look(im)
            study['shots'].append(dict(n=i + 1, file=p.name, **L))
            items.append((f'{i + 1}  {p.name[:22]}', im, L['colours']))
        whole = Image.new('RGB', (96 * len(items), 96))
        for i, (_, im, _) in enumerate(items):
            whole.paste(im.resize((96, 96)), (96 * i, 0))
    else:
        info = probe(src)
        if not info['has_video']:
            sys.exit('No video stream in this file.')
        fps = info['fps']
        step = max(1, info['frames'] // 6000)
        g = gray_frames(src, info, 96, step)
        d = np.zeros(len(g), dtype=np.float32)
        d[1:] = np.abs(g[1:] - g[:-1]).mean((1, 2))
        cuts = find_cuts(d)
        bounds = [0] + cuts + [len(g)]
        study.update(kind='video', width=info['width'], height=info['height'], fps=fps, frames=info['frames'],
                     duration=round(info['duration'], 2), cuts=[c * step for c in cuts], shots=[])
        mids = []
        for i in range(len(bounds) - 1):
            s0, s1 = bounds[i], bounds[i + 1] - 1
            mid = ((s0 + s1) // 2) * step
            inner = d[s0 + 1:s1 + 1]
            shot = dict(n=i + 1, start=s0 * step, end=s1 * step + step - 1, seconds=round((s1 - s0 + 1) * step / fps, 2),
                        motion=round(float(inner.mean()) if len(inner) else 0.0, 2), key_frame=mid)
            if i < a.max_shots * 3:                               # the look is read on the middle frame of the shot
                im = rgb_frame(src, info, mid, 360)
                if im is not None:
                    shot.update(look(im)); mids.append(im)
                    if len(items) < a.max_shots:
                        items.append((f"{i + 1}  f{shot['start']}  {shot['seconds']}s", im, shot['colours']))
            study['shots'].append(shot)
        study['shots'] = [s for s in study['shots'] if 'tonal_range' in s] or study['shots']
        study['average_shot_s'] = round(float(np.mean([s['seconds'] for s in study['shots']])), 2)
        whole = Image.new('RGB', (96 * max(1, len(mids)), 96))
        for i, im in enumerate(mids):
            whole.paste(im.resize((96, 96)), (96 * i, 0))
        if info['has_audio']:
            from music_hits import find_hits, SR as HIT_SR
            hits = np.array([t for t, _, _ in find_hits(audio(src, HIT_SR), 'low')])
            if len(hits) > 3:
                cut_t = np.array(study['cuts']) / fps
                on = int(sum(np.abs(hits - c).min() <= 2 / fps for c in cut_t)) if len(cut_t) else 0
                study['sound'] = dict(hits=int(len(hits)), typical_gap_s=round(float(np.median(np.diff(hits))), 3),
                                      cuts=int(len(cut_t)), cuts_on_a_hit=on, hit_frames=[round(float(t * fps), 1) for t in hits[:400]])
            else:
                study['sound'] = None
    study['colours'] = palette(whole, 6)
    study['reading'] = words(study)
    sheet(items, out / 'sheet.jpg')
    (out / 'study.json').write_text(json.dumps(study, indent=1), encoding='utf-8')

    if study['kind'] == 'video':
        print(f"{src.name}: {study['width']}x{study['height']}, {study['fps']:g} fps, {study['duration']} s")
    for line in study['reading']:
        print(line)
    print(f'\nwrote {out / "study.json"} and {out / "sheet.jpg"}')


if __name__ == '__main__':
    main()
