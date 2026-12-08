"""Small helpers shared by the scripts: read video frames and audio through ffmpeg. Needs ffmpeg/ffprobe, numpy, Pillow."""
import json, shutil, subprocess, sys

try:
    import numpy as np
except ImportError:
    sys.exit('This script needs numpy:  pip install numpy pillow')


def need_ffmpeg():
    for tool in ('ffmpeg', 'ffprobe'):
        if not shutil.which(tool):
            sys.exit(f'{tool} was not found. Install ffmpeg (https://ffmpeg.org) and make sure it is on the PATH.')


def probe(path):
    """size, fps, frame count, duration and whether there is sound"""
    need_ffmpeg()
    r = subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'Could not read {path}: {r.stderr.strip()[:300]}')
    info = json.loads(r.stdout)
    v = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    a = next((s for s in info['streams'] if s['codec_type'] == 'audio'), None)
    out = dict(has_video=v is not None, has_audio=a is not None, duration=float(info['format'].get('duration', 0) or 0))
    if a:
        out.update(channels=int(a.get('channels', 1) or 1), sample_rate=int(a.get('sample_rate', 48000) or 48000))
    if v:
        num, den = (v.get('avg_frame_rate') or v.get('r_frame_rate') or '30/1').split('/')
        fps = float(num) / float(den) if float(den) else 30.0
        n = int(v['nb_frames']) if str(v.get('nb_frames', '')).isdigit() else int(round(out['duration'] * fps))
        out.update(width=int(v['width']), height=int(v['height']), fps=fps, frames=n, codec=v.get('codec_name', ''))
    return out


def small_size(info, width):
    h = int(round(info['height'] * width / info['width'] / 2)) * 2
    return width, max(2, h)


def gray_frames(path, info, width=96, step=1):
    """every `step`-th frame as a small grey float32 array (h, w), stacked: (n, h, w)"""
    w, h = small_size(info, width)
    vf = f'scale={w}:{h}:flags=area,format=gray'
    if step > 1:
        vf = f"select='not(mod(n\\,{step}))'," + vf
    cmd = ['ffmpeg', '-v', 'error', '-i', str(path), '-an', '-vf', vf, '-fps_mode', 'passthrough', '-f', 'rawvideo', '-']
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (w * h)
    return np.frombuffer(raw[:n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.float32)


def rgb_frame(path, info, n, width=540):
    """frame number n as a PIL image, `width` pixels wide"""
    from PIL import Image
    w, h = small_size(info, width)
    t = max(0.0, n / info['fps'])
    cmd = ['ffmpeg', '-v', 'error', '-ss', f'{t:.5f}', '-i', str(path), '-an', '-frames:v', '1',
           '-vf', f'scale={w}:{h}:flags=area,format=rgb24', '-f', 'rawvideo', '-']
    raw = subprocess.run(cmd, capture_output=True).stdout
    if len(raw) < w * h * 3:
        return None
    return Image.frombuffer('RGB', (w, h), raw[:w * h * 3], 'raw', 'RGB', 0, 1).copy()


def audio(path, sr=22050, mono=True):
    """float32 samples at `sr`: mono (n,) by default, or every channel (n, channels) with mono=False.
    An empty array when the file has no sound. The channels are averaged here, because ffmpeg's own
    stereo-to-mono mix can come out louder than either channel and report clipping that is not there."""
    info = probe(path)
    if not info['has_audio']:
        return np.zeros(0, dtype=np.float32) if mono else np.zeros((0, 1), dtype=np.float32)
    ch = info['channels']
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-vn', '-ac', str(ch), '-ar', str(sr), '-f', 'f32le', '-'],
                         capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.float32)
    x = x[:len(x) // ch * ch].reshape(-1, ch)
    return x.mean(1).astype(np.float32) if mono else x.copy()


def runs(mask, min_len):
    """[(start, end_inclusive)] of every run of True at least min_len long"""
    out, start = [], None
    for i, m in enumerate(list(mask) + [False]):
        if m and start is None:
            start = i
        elif not m and start is not None:
            if i - start >= min_len:
                out.append((start, i - 1))
            start = None
    return out


def find_cuts(d):
    """indices i where frame i starts a new shot. d[i] = mean absolute difference between frame i-1 and frame i (d[0] = 0)"""
    cuts = []
    n = len(d)
    if n < 4:
        return cuts
    floor = max(9.0, 6.0 * float(np.median(d)))
    for i in range(1, n):
        if d[i] < floor:
            continue
        lo, hi = max(1, i - 4), min(n, i + 5)
        around = np.concatenate([d[lo:i], d[i + 1:hi]])
        if len(around) == 0 or d[i] > 3.0 * (float(around.mean()) + 0.5):
            if not cuts or i - cuts[-1] > 2:
                cuts.append(i)
    return cuts


def palette(img, k=5):
    """the k main colours of a PIL image: [(hex, share)] from the most to the least common"""
    q = img.resize((96, max(1, img.height * 96 // img.width))).quantize(k, method=0)
    pal = q.getpalette()[:k * 3]
    counts = sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    return [('#%02x%02x%02x' % tuple(pal[i * 3:i * 3 + 3]), round(c / total, 3)) for c, i in counts]
