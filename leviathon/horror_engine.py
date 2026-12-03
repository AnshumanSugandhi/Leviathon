#!/usr/bin/env python3
"""
Manish The Tech 2D Horror Story Studio - Pure 2D Vector & Puppet Engine (v7.0)
Exact visual & animation parity with:
  - Style A (lineless_vector): Clean geometric lineless flat-vector dark horror
    motion graphics (e.g., Paanchvi Roti style)
  - Style B (cutout_ink): Thick ink-outlined hinged paper-doll cutout puppet
    animation (e.g., Terahvi Seedhi style)

Zero AI image generation. Zero static slideshows. Zero watermarks.
Streams 1920x1080 30fps BGRA frames directly to FFmpeg via pipe.
"""

import json
import os
import math
import subprocess
import cairo


# ============================================================================
# 1. COLOR & EASING UTILITIES
# ============================================================================
def hex_rgba(hex_str, alpha=1.0):
    h = hex_str.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (r, g, b, alpha)


def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return 2 * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 2) / 2


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def lerp(a, b, t):
    return a + (b - a) * max(0.0, min(1.0, t))


def load_lipsync(json_path):
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("frames", [])


def get_mouth_state(lipsync_frames, frame_idx):
    if not lipsync_frames:
        return "closed"
    idx = max(0, min(frame_idx, len(lipsync_frames) - 1))
    return lipsync_frames[idx].get("mouth", "closed")


def is_blinking(t, offset=0.0, interval=3.4, blink_dur=0.14):
    phase = (t + offset) % interval
    return phase > (interval - blink_dur)


# ============================================================================
# 2. ATMOSPHERE, LIGHTING & VFX PRIMITIVES
# ============================================================================
def draw_radial_spotlight(ctx, w, h, cx, cy, inner_hex="#3A2212", outer_hex="#070709", radius=680, inner_alpha=0.85):
    ctx.set_source_rgba(*hex_rgba(outer_hex, 1.0))
    ctx.rectangle(0, 0, w, h)
    ctx.fill()
    pat = cairo.RadialGradient(cx, cy, 20, cx, cy, radius)
    pat.add_color_stop_rgba(0.0, *hex_rgba(inner_hex, inner_alpha))
    pat.add_color_stop_rgba(0.65, *hex_rgba(inner_hex, inner_alpha * 0.35))
    pat.add_color_stop_rgba(1.0, *hex_rgba(outer_hex, 0.0))
    ctx.set_source(pat)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()


def draw_vignette(ctx, w, h, strength=0.72):
    pat = cairo.RadialGradient(w / 2, h / 2, h * 0.28, w / 2, h / 2, w * 0.68)
    pat.add_color_stop_rgba(0, 0, 0, 0, 0.0)
    pat.add_color_stop_rgba(1, 0, 0, 0, strength)
    ctx.set_source(pat)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()


def draw_flickering_diya(ctx, x, y, t, scale=1.0, ink_outline=False):
    flicker = 1.0 + 0.06 * math.sin(t * 9.3) + 0.04 * math.cos(t * 15.7)
    # Warm glow halo
    pat = cairo.RadialGradient(x, y - 24 * scale, 5, x, y - 24 * scale, 180 * scale * flicker)
    pat.add_color_stop_rgba(0.0, 1.0, 0.78, 0.32, 0.55)
    pat.add_color_stop_rgba(0.5, 0.92, 0.52, 0.15, 0.22)
    pat.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
    ctx.set_source(pat)
    ctx.arc(x, y - 24 * scale, 180 * scale * flicker, 0, math.tau)
    ctx.fill()

    # Clay bowl
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(scale, scale)
    ctx.move_to(-36, 0)
    ctx.curve_to(-28, 22, 28, 22, 36, 0)
    ctx.line_to(28, -5)
    ctx.line_to(-28, -5)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba("#8C4A27"))
    ctx.fill_preserve()
    if ink_outline:
        ctx.set_source_rgba(0.06, 0.06, 0.06, 1.0)
        ctx.set_line_width(3.0)
        ctx.stroke()
    else:
        ctx.new_path()

    # Flame
    sway = math.sin(t * 11.2) * 3.5
    fh = 38 * flicker
    ctx.move_to(0, -4)
    ctx.curve_to(-14, -fh * 0.45, -8 + sway, -fh * 0.85, sway, -fh)
    ctx.curve_to(8 + sway, -fh * 0.85, 14, -fh * 0.45, 0, -4)
    ctx.set_source_rgba(*hex_rgba("#FFB703", 0.95))
    ctx.fill()

    ctx.move_to(0, -6)
    ctx.curve_to(-6, -fh * 0.35, -3 + sway * 0.5, -fh * 0.65, sway * 0.5, -fh * 0.72)
    ctx.curve_to(3 + sway * 0.5, -fh * 0.65, 6, -fh * 0.35, 0, -6)
    ctx.set_source_rgba(1.0, 0.98, 0.82, 0.95)
    ctx.fill()
    ctx.restore()


def draw_swinging_lantern(ctx, x, y, t, scale=1.0, ink_outline=True):
    swing = math.sin(t * 2.8) * 0.08
    flicker = 1.0 + 0.05 * math.sin(t * 10.5)
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(swing)
    ctx.scale(scale, scale)

    # Light cone/halo
    pat = cairo.RadialGradient(0, 52, 8, 0, 52, 260 * flicker)
    pat.add_color_stop_rgba(0.0, 1.0, 0.82, 0.35, 0.50)
    pat.add_color_stop_rgba(0.45, 0.95, 0.62, 0.18, 0.20)
    pat.add_color_stop_rgba(1.0, 0, 0, 0, 0.0)
    ctx.set_source(pat)
    ctx.arc(0, 52, 260 * flicker, 0, math.tau)
    ctx.fill()

    # Handle ring
    ctx.set_line_width(4.0)
    ctx.set_source_rgba(*hex_rgba("#2B2B2B"))
    ctx.arc(0, 8, 12, math.pi, 0)
    ctx.stroke()

    # Glass body
    ctx.move_to(-22, 24)
    ctx.line_to(22, 24)
    ctx.line_to(26, 78)
    ctx.line_to(-26, 78)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba("#FFD166", 0.85))
    ctx.fill_preserve()
    if ink_outline:
        ctx.set_source_rgba(0.07, 0.07, 0.07, 1.0)
        ctx.set_line_width(3.5)
        ctx.stroke()
    else:
        ctx.new_path()

    # Cap & Base
    for rx, ry, rw, rh in [(-28, 16, 56, 10), (-30, 76, 60, 14)]:
        ctx.rectangle(rx, ry, rw, rh)
        ctx.set_source_rgba(*hex_rgba("#3D342E"))
        ctx.fill_preserve()
        if ink_outline:
            ctx.set_source_rgba(0.07, 0.07, 0.07, 1.0)
            ctx.set_line_width(3.5)
            ctx.stroke()
        else:
            ctx.new_path()

    # Inner flame
    ctx.move_to(0, 68)
    ctx.curve_to(-9, 54, -5, 42, 0, 36 * flicker)
    ctx.curve_to(5, 42, 9, 54, 0, 68)
    ctx.set_source_rgba(1.0, 0.96, 0.72, 0.95)
    ctx.fill()
    ctx.restore()


def draw_floating_particles(ctx, w, h, t, count=36, color_hex="#FFFFFF", mode="dust", alpha_scale=0.55):
    for i in range(count):
        seed = (i * 9301 + 49297) % 233280
        rx = (seed % 1000) / 1000.0
        ry = ((seed * 7) % 1000) / 1000.0
        sz = 2.0 + (i % 4) * 1.4
        if mode == "snow":
            px = (rx * w + math.sin(t * 1.3 + i) * 35 + t * 28) % w
            py = (ry * h + t * (45 + (i % 5) * 14)) % h
        elif mode == "ash":
            px = (rx * w + math.sin(t * 2.1 + i) * 28) % w
            py = (ry * h - t * (38 + (i % 4) * 12)) % h
        elif mode == "embers":
            px = (rx * w + math.sin(t * 3.0 + i) * 42) % w
            py = (ry * h - t * (70 + (i % 5) * 18)) % h
        else:  # dust
            px = (rx * w + math.sin(t * 0.7 + i) * 22) % w
            py = (ry * h + math.cos(t * 0.6 + i * 1.3) * 18) % h
        a = alpha_scale * (0.45 + 0.55 * abs(math.sin(t * 1.8 + i)))
        ctx.set_source_rgba(*hex_rgba(color_hex, a))
        ctx.arc(px, py, sz, 0, math.tau)
        ctx.fill()


def draw_sepia_flashback(ctx, w, h, t):
    # Warm sepia wash
    ctx.set_source_rgba(*hex_rgba("#B5894C", 0.24))
    ctx.rectangle(0, 0, w, h)
    ctx.fill()
    # Vertical film scratches
    ctx.set_line_width(1.6)
    for i in range(4):
        sx = ((i * 437 + int(t * 14) * (17 + i * 9)) % w)
        ctx.set_source_rgba(0.95, 0.88, 0.72, 0.22)
        ctx.move_to(sx, 0)
        ctx.line_to(sx + math.sin(t + i) * 2, h)
        ctx.stroke()
    draw_vignette(ctx, w, h, strength=0.68)


def draw_shockwave_rings(ctx, cx, cy, progress, color_hex="#FFFFFF", ring_count=3):
    for r_idx in range(ring_count):
        p = progress - r_idx * 0.16
        if 0.0 < p < 1.0:
            rad = 35 + 480 * ease_out(p)
            alpha = 0.75 * (1.0 - p)
            ctx.set_source_rgba(*hex_rgba(color_hex, alpha))
            ctx.set_line_width(max(1.2, 4.5 * (1.0 - p)))
            ctx.new_sub_path()
            ctx.arc(cx, cy, rad, 0, math.tau)
            ctx.stroke()


def jumpscare_shake(local_t, dur=0.35, amp=26.0):
    if local_t < 0 or local_t > dur:
        return (0.0, 0.0, 1.0)
    decay = 1.0 - (local_t / dur)
    dx = math.sin(local_t * 82.0) * amp * decay
    dy = math.cos(local_t * 97.0) * amp * 0.7 * decay
    sc = 1.0 + 0.05 * decay
    return (dx, dy, sc)


# ============================================================================
# 3. MODULAR INDIAN 2D CHARACTER RIGS (STYLE A LINELESS & STYLE B CUTOUT INK)
# ============================================================================
def _stroke_if_ink(ctx, ink_outline, lw=3.5):
    if ink_outline:
        ctx.set_source_rgba(0.06, 0.06, 0.06, 1.0)
        ctx.set_line_width(lw)
        ctx.stroke()
    else:
        ctx.new_path()


def draw_character_bust(
    ctx, cx, cy, scale=1.0, t=0.0,
    style="lineless_vector",
    skin="#8D5A3B",
    hair="#181515",
    shirt="#2A3E68",
    hood_color=None,       # e.g. "#E8E2D8" for Dadi saree hood, "#1E4D3B" for Maa dupatta
    hood_border="#8B1E24", # saree/dupatta border trim
    bindi_color=None,      # e.g. "#C1121F"
    tilak=False,           # 3 horizontal vibhuti lines + red dot for Tantrik/Pandit
    mustache=False,
    beard_color=None,
    glasses=False,
    nose_pin=False,
    earrings=False,
    mouth_state="closed",  # "closed" | "half" | "open"
    emotion="neutral",     # "neutral" | "scared" | "angry" | "sad" | "human_villain" | "possessed" | "sinister"
    look_x=0.0,            # -1.0 (left) to +1.0 (right)
    look_y=0.0,
    red_eyes=False,
    sweat=False,
    tears=False,
    blink_offset=0.0
):
    ink = (style == "cutout_ink")
    breath_y = math.sin(t * 2.1) * 3.5 * scale
    blinking = is_blinking(t, offset=blink_offset)

    ctx.save()
    ctx.translate(cx, cy + breath_y)
    ctx.scale(scale, scale)

    # 1. Back hood / saree pallu drape (anchored deep down to y=480 to prevent floating cutout edge)
    if hood_color:
        ctx.move_to(-195, 480)
        ctx.curve_to(-178, 140, -142, -185, 0, -195)
        ctx.curve_to(142, -185, 178, 140, 195, 480)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(hood_color))
        ctx.fill_preserve()
        if hood_border:
            ctx.set_source_rgba(*hex_rgba(hood_border))
            ctx.set_line_width(10.0)
            ctx.stroke_preserve()
        _stroke_if_ink(ctx, ink, 4.0)

    # 2. Shoulders / Torso (anchored deep down to y=480 with soft curved shoulders)
    ctx.move_to(-185, 480)
    ctx.curve_to(-165, 210, -118, 122, 0, 118)
    ctx.curve_to(118, 122, 165, 210, 185, 480)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(shirt))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink, 4.0)
    # Subtle neckline V-seam
    ctx.set_source_rgba(0, 0, 0, 0.18)
    ctx.set_line_width(3.2)
    ctx.move_to(-32, 124)
    ctx.curve_to(-10, 154, 10, 154, 32, 124)
    ctx.stroke()

    # Neck
    ctx.rectangle(-28, 72, 56, 62)
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink, 3.0)
    # Neck shadow under chin
    ctx.set_source_rgba(0, 0, 0, 0.22)
    ctx.arc(0, 74, 34, 0, math.pi)
    ctx.fill()

    # 3. Ears
    for side in (-1, 1):
        ctx.save()
        ctx.translate(side * 98, -10)
        ctx.scale(0.65, 1.0)
        ctx.arc(0, 0, 24, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba(skin))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink, 3.5)
        ctx.restore()
        if earrings:
            ctx.set_source_rgba(*hex_rgba("#F5B700"))
            ctx.set_line_width(4.5)
            ctx.arc(side * 102, 16, 10, 0, math.tau)
            ctx.stroke()

    # 4. Head shape (tapered organic oval)
    ctx.move_to(0, -142)
    ctx.curve_to(96, -142, 106, -45, 92, 32)
    ctx.curve_to(78, 92, 34, 118, 0, 120)
    ctx.curve_to(-34, 118, -78, 92, -92, 32)
    ctx.curve_to(-106, -45, -96, -142, 0, -142)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink, 4.0)

    # Subtle cheek/jaw side shading (lineless depth)
    if not ink:
        pat = cairo.LinearGradient(-100, 0, 100, 0)
        pat.add_color_stop_rgba(0.0, 0, 0, 0, 0.16)
        pat.add_color_stop_rgba(0.25, 0, 0, 0, 0.0)
        pat.add_color_stop_rgba(0.75, 0, 0, 0, 0.0)
        pat.add_color_stop_rgba(1.0, 0, 0, 0, 0.16)
        ctx.set_source(pat)
        ctx.move_to(0, -142)
        ctx.curve_to(96, -142, 106, -45, 92, 32)
        ctx.curve_to(78, 92, 34, 118, 0, 120)
        ctx.curve_to(-34, 118, -78, 92, -92, 32)
        ctx.curve_to(-106, -45, -96, -142, 0, -142)
        ctx.fill()

    # 5. Hair (spiky/parted top if no hood, or gray parted hairline under hood)
    if hood_color:
        ctx.move_to(-88, -68)
        ctx.curve_to(-68, -134, 68, -134, 88, -68)
        ctx.curve_to(50, -98, 12, -104, 0, -112)
        ctx.curve_to(-12, -104, -50, -98, -88, -68)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill()
    else:
        ctx.move_to(-98, -32)
        ctx.curve_to(-110, -135, -55, -162, 0, -158)
        ctx.curve_to(55, -162, 110, -135, 98, -32)
        ctx.line_to(84, -76)
        ctx.line_to(52, -92)
        ctx.line_to(26, -68)
        ctx.line_to(0, -98)
        ctx.line_to(-28, -66)
        ctx.line_to(-58, -90)
        ctx.line_to(-84, -74)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink, 3.5)

    # 6. Forehead marks (Bindi / Tilak)
    if bindi_color:
        ctx.set_source_rgba(*hex_rgba(bindi_color))
        ctx.arc(0, -64, 7.5, 0, math.tau)
        ctx.fill()
    if tilak:
        ctx.set_source_rgba(0.92, 0.92, 0.92, 0.92)
        ctx.set_line_width(4.5)
        for ty in (-78, -68, -58):
            ctx.move_to(-32, ty)
            ctx.line_to(32, ty)
            ctx.stroke()
        ctx.set_source_rgba(*hex_rgba("#D62828"))
        ctx.arc(0, -68, 6.5, 0, math.tau)
        ctx.fill()

    # 7. Eyes (multi-layer + blink + pupil dart + red horror glow)
    for side in (-1, 1):
        ex, ey = side * 40, -24
        if blinking and not red_eyes:
            ctx.set_source_rgba(0.10, 0.07, 0.06, 0.9)
            ctx.set_line_width(4.0)
            ctx.move_to(ex - 20, ey)
            ctx.curve_to(ex - 8, ey + 7, ex + 8, ey + 7, ex + 20, ey)
            ctx.stroke()
        else:
            # Sclera
            ctx.save()
            ctx.translate(ex, ey)
            ctx.scale(1.0, 0.78 if emotion != "scared" else 0.95)
            ctx.arc(0, 0, 21, 0, math.tau)
            if red_eyes or emotion == "possessed":
                ctx.set_source_rgba(0.08, 0.04, 0.05, 1.0)
            else:
                ctx.set_source_rgba(0.96, 0.95, 0.92, 1.0)
            ctx.fill_preserve()
            _stroke_if_ink(ctx, ink, 3.0)
            ctx.restore()

            # Pupil / Iris
            px = ex + look_x * 6.5
            py = ey + look_y * 4.5
            if red_eyes or emotion == "possessed":
                pat = cairo.RadialGradient(px, py, 1, px, py, 18)
                pat.add_color_stop_rgba(0.0, 1.0, 0.15, 0.15, 1.0)
                pat.add_color_stop_rgba(0.5, 0.9, 0.05, 0.05, 0.7)
                pat.add_color_stop_rgba(1.0, 0.9, 0.0, 0.0, 0.0)
                ctx.set_source(pat)
                ctx.arc(px, py, 18, 0, math.tau)
                ctx.fill()
                ctx.set_source_rgba(1.0, 0.85, 0.85, 0.95)
                ctx.arc(px, py, 3.5, 0, math.tau)
                ctx.fill()
            else:
                ctx.set_source_rgba(0.12, 0.08, 0.06, 1.0)
                ctx.arc(px, py, 9.5 if emotion != "scared" else 7.0, 0, math.tau)
                ctx.fill()
                # Specular catchlight
                ctx.set_source_rgba(1.0, 1.0, 1.0, 0.9)
                ctx.arc(px - 3, py - 3, 2.8, 0, math.tau)
                ctx.fill()

        # Eyebrows
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.set_line_width(5.5)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        if emotion in ("angry", "sinister", "human_villain"):
            ctx.move_to(ex - side * 20, ey - 22)
            ctx.line_to(ex + side * 20, ey - 32)
        elif emotion == "scared" or emotion == "sad":
            ctx.move_to(ex - side * 20, ey - 32)
            ctx.line_to(ex + side * 20, ey - 22)
        else:
            ctx.move_to(ex - 20, ey - 26)
            ctx.curve_to(ex, ey - 32, ex, ey - 32, ex + 20, ey - 26)
        ctx.stroke()

    # Glasses (optional, like Nani / Dadaji)
    if glasses:
        ctx.set_source_rgba(0.12, 0.12, 0.12, 0.95)
        ctx.set_line_width(3.8)
        for side in (-1, 1):
            ctx.arc(side * 40, -24, 26, 0, math.tau)
            ctx.stroke()
        ctx.move_to(-14, -24)
        ctx.line_to(14, -24)
        ctx.stroke()

    # Cold half-lidded upper-eyelid shadow for human_villain (calculating, grounded dread)
    if emotion == "human_villain" and not blinking:
        for side in (-1, 1):
            ex, ey = side * 40, -24
            ctx.set_source_rgba(*hex_rgba(skin, 0.92))
            ctx.rectangle(ex - 23, ey - 22, 46, 11)
            ctx.fill()
            ctx.set_source_rgba(0.10, 0.06, 0.05, 0.85)
            ctx.set_line_width(3.2)
            ctx.move_to(ex - 21, ey - 11)
            ctx.line_to(ex + 21, ey - 11)
            ctx.stroke()

    # 8. Nose & Nose pin
    ctx.set_source_rgba(0, 0, 0, 0.26)
    ctx.set_line_width(3.2)
    ctx.move_to(0, -12)
    ctx.line_to(-4, 22)
    ctx.line_to(8, 25)
    ctx.stroke()
    if nose_pin:
        ctx.set_source_rgba(*hex_rgba("#F5B700"))
        ctx.arc(12, 22, 4.0, 0, math.tau)
        ctx.fill()

    # 9. Beard / Mustache (optional)
    if beard_color:
        ctx.set_source_rgba(*hex_rgba(beard_color))
        ctx.set_line_width(4.0)
        for bx in range(-62, 65, 12):
            ctx.move_to(bx, 68)
            ctx.line_to(bx * 0.92, 136 + (abs(bx) % 10))
            ctx.stroke()
    if mustache:
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.move_to(0, 40)
        ctx.curve_to(-18, 34, -36, 44, -46, 52)
        ctx.curve_to(-26, 52, -12, 48, 0, 45)
        ctx.curve_to(12, 48, 26, 52, 46, 52)
        ctx.curve_to(36, 44, 18, 34, 0, 40)
        ctx.fill()

    # 10. Audio-Driven Lip-Sync Mouth (closed / half / open)
    my = 62
    if emotion == "human_villain" and mouth_state == "closed":
        # Cold, calculating asymmetric human smirk (strictly NO monster fangs)
        ctx.set_source_rgba(0.16, 0.06, 0.06, 0.95)
        ctx.set_line_width(4.2)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(-24, my + 4)
        ctx.curve_to(-4, my + 6, 12, my + 2, 28, my - 7)
        ctx.stroke()
    elif emotion == "sinister":
        # Wide creepy smile with jagged teeth
        ctx.move_to(-48, my - 4)
        ctx.curve_to(-20, my + 34, 20, my + 34, 48, my - 4)
        ctx.curve_to(20, my + 8, -20, my + 8, -48, my - 4)
        ctx.set_source_rgba(0.08, 0.02, 0.03, 1.0)
        ctx.fill()
        ctx.set_source_rgba(0.95, 0.95, 0.95, 0.95)
        for tx in range(-36, 37, 12):
            ctx.move_to(tx - 4, my + 3)
            ctx.line_to(tx, my + 16)
            ctx.line_to(tx + 4, my + 3)
            ctx.fill()
    elif mouth_state == "open":
        ctx.save()
        ctx.translate(0, my + 4)
        ctx.scale(1.0, 0.72)
        ctx.arc(0, 0, 22, 0, math.tau)
        ctx.set_source_rgba(0.14, 0.04, 0.05, 1.0)
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink, 2.8)
        # Subtle upper teeth
        ctx.set_source_rgba(0.94, 0.92, 0.88, 0.92)
        ctx.rectangle(-12, -17, 24, 6)
        ctx.fill()
        ctx.restore()
    elif mouth_state == "half":
        ctx.save()
        ctx.translate(0, my + 2)
        ctx.scale(1.0, 0.42)
        ctx.arc(0, 0, 17, 0, math.tau)
        ctx.set_source_rgba(0.18, 0.06, 0.07, 1.0)
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink, 2.5)
        ctx.restore()
    else:
        ctx.set_source_rgba(0.16, 0.07, 0.07, 0.92)
        ctx.set_line_width(4.0)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        if emotion in ("scared", "sad"):
            ctx.move_to(-20, my + 6)
            ctx.curve_to(-8, my - 4, 8, my - 4, 20, my + 6)
        else:
            ctx.move_to(-22, my)
            ctx.curve_to(-6, my + 4, 6, my + 4, 22, my)
        ctx.stroke()

    # 11. Sweat drops / Tears
    if sweat:
        drop_y = -68 + ((t * 24) % 34)
        ctx.set_source_rgba(0.78, 0.92, 1.0, 0.85)
        ctx.move_to(68, drop_y - 12)
        ctx.curve_to(61, drop_y, 61, drop_y + 8, 68, drop_y + 8)
        ctx.curve_to(75, drop_y + 8, 75, drop_y, 68, drop_y - 12)
        ctx.fill()
    if tears:
        for side in (-1, 1):
            ty = -4 + ((t * 32 + (side * 12)) % 56)
            ctx.set_source_rgba(0.75, 0.90, 1.0, 0.82)
            ctx.arc(side * 38, ty, 4.5, 0, math.tau)
            ctx.fill()

    ctx.restore()


# ============================================================================
# 4. ARTICULATED 5-FINGER HAND & FOREARM (FOR CLOSE-UP ACTION SHOTS)
# ============================================================================
def draw_articulated_hand(ctx, x, y, angle=0.0, scale=1.0, skin="#8D5A3B", sleeve="#E8E2D8", bangles=None, ink_outline=False, flip_x=False):
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(angle)
    if flip_x:
        ctx.scale(-scale, scale)
    else:
        ctx.scale(scale, scale)

    # Forearm / sleeve
    ctx.rectangle(-340, -34, 260, 68)
    ctx.set_source_rgba(*hex_rgba(sleeve))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink_outline, 3.5)

    # Bangles (optional list of hex colors)
    if bangles:
        for idx, bcol in enumerate(bangles):
            ctx.rectangle(-96 + idx * 10, -36, 7, 72)
            ctx.set_source_rgba(*hex_rgba(bcol))
            ctx.fill()

    # Palm
    ctx.move_to(-80, -30)
    ctx.line_to(10, -34)
    ctx.curve_to(35, -34, 42, -10, 42, 0)
    ctx.curve_to(42, 16, 30, 32, 8, 32)
    ctx.line_to(-80, 28)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink_outline, 3.2)

    # 4 Fingers + Thumb (distinct curved capsules)
    fingers = [
        (36, -24, 58, 13, -0.08),
        (40, -9,  66, 13, 0.0),
        (38, 6,   62, 13, 0.06),
        (32, 20,  50, 12, 0.14),
        (6,  -30, 44, 14, -0.58)  # Thumb
    ]
    for fx, fy, fl, fw, fa in fingers:
        ctx.save()
        ctx.translate(fx, fy)
        ctx.rotate(fa)
        ctx.move_to(0, -fw / 2)
        ctx.line_to(fl - fw / 2, -fw / 2)
        ctx.arc(fl - fw / 2, 0, fw / 2, -math.pi / 2, math.pi / 2)
        ctx.line_to(0, fw / 2)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(skin))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, 2.8)
        ctx.restore()

    ctx.restore()


# ============================================================================
# 5. STYLE B: FULL-BODY HINGED PAPER-DOLL PUPPET (WALKING / CLIMBING / LANTERN)
# ============================================================================
def draw_puppet_character(
    ctx, x, y, scale=1.0, t=0.0,
    skin="#8D5A3B", outfit="#EAE4D8", trim="#2A4D69", hair="#E5E5E5",
    walk_phase=0.0, left_arm_deg=18.0, right_arm_deg=-18.0,
    hold_lantern_right=False, glasses=False, facing="front", mouth_state="closed"
):
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(scale, scale)
    lw = 4.0

    # Legs with walk cycle
    leg_swing = math.sin(walk_phase) * 18.0
    for side, ang in [(-1, leg_swing), (1, -leg_swing)]:
        ctx.save()
        ctx.translate(side * 18, 90)
        ctx.rotate(math.radians(ang))
        ctx.rectangle(-10, 0, 20, 74)
        ctx.set_source_rgba(*hex_rgba(skin))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, lw)
        # Foot
        ctx.arc(0, 76, 12, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba("#4A3525"))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, lw)
        ctx.restore()

    # Arms (hinged joints)
    for side, deg in [(-1, left_arm_deg), (1, right_arm_deg)]:
        ctx.save()
        ctx.translate(side * 42, -22)
        ctx.rotate(math.radians(deg))
        ctx.rectangle(-11, 0, 22, 78)
        ctx.set_source_rgba(*hex_rgba(outfit))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, lw)
        # Joint hinge dot
        ctx.arc(0, 4, 8, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba(outfit))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, 3.0)
        # Hand
        ctx.arc(0, 84, 13, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba(skin))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, lw)
        if side == 1 and hold_lantern_right:
            draw_swinging_lantern(ctx, 0, 84, t, scale=0.75, ink_outline=True)
        ctx.restore()

    # Torso / Dress
    ctx.move_to(-38, -32)
    ctx.line_to(38, -32)
    ctx.line_to(52, 108)
    ctx.line_to(-52, 108)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(outfit))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, True, lw)

    # Diagonal saree/strap trim
    if trim:
        ctx.set_source_rgba(*hex_rgba(trim))
        ctx.set_line_width(7.0)
        ctx.move_to(-34, -28)
        ctx.line_to(44, 96)
        ctx.stroke()

    # Head
    if facing == "back":
        ctx.arc(0, -76, 44, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, lw)
        # Hair bun
        ctx.arc(0, -120, 22, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, lw)
    else:
        draw_character_bust(
            ctx, 0, -76, scale=0.42, t=t, style="cutout_ink",
            skin=skin, hair=hair, shirt=outfit, glasses=glasses,
            mouth_state=mouth_state
        )

    ctx.restore()


# ============================================================================
# 6. HORROR PROPS: NIGHT WINDOW, PENDULUM CLOCK, CHAPTER CARD, POP-UP TEXT
# ============================================================================
def draw_night_window(ctx, cx, cy, w, h, t, red_eyes_alpha=0.0, snow=False):
    x0, y0 = cx - w / 2, cy - h / 2
    # Night sky inside window
    ctx.rectangle(x0, y0, w, h)
    ctx.set_source_rgba(*hex_rgba("#121A33"))
    ctx.fill()

    # Full moon
    ctx.set_source_rgba(*hex_rgba("#D8E2F2", 0.92))
    ctx.arc(x0 + w * 0.24, y0 + h * 0.24, min(w, h) * 0.13, 0, math.tau)
    ctx.fill()

    # Swaying tree silhouette outside
    sway = math.sin(t * 1.4) * 8.0
    ctx.set_source_rgba(*hex_rgba("#080B14", 0.95))
    ctx.rectangle(x0 + w * 0.68, y0 + h * 0.45, 28, h * 0.55)
    ctx.fill()
    for ox, oy, rad in [(0.62, 0.36, 78), (0.76, 0.32, 86), (0.68, 0.22, 72), (0.82, 0.48, 65)]:
        ctx.arc(x0 + w * ox + sway, y0 + h * oy, rad, 0, math.tau)
        ctx.fill()

    # Glowing crimson eyes in the tree/darkness
    if red_eyes_alpha > 0.01:
        ex, ey = x0 + w * 0.70 + sway * 0.5, y0 + h * 0.38
        for side in (-16, 16):
            pat = cairo.RadialGradient(ex + side, ey, 2, ex + side, ey, 24)
            pat.add_color_stop_rgba(0, 1.0, 0.12, 0.12, red_eyes_alpha)
            pat.add_color_stop_rgba(1, 1.0, 0.0, 0.0, 0.0)
            ctx.set_source(pat)
            ctx.arc(ex + side, ey, 24, 0, math.tau)
            ctx.fill()

    if snow:
        ctx.save()
        ctx.rectangle(x0, y0, w, h)
        ctx.clip()
        draw_floating_particles(ctx, int(w + x0), int(h + y0), t, count=28, color_hex="#E2EEFF", mode="snow", alpha_scale=0.65)
        ctx.restore()

    # Window iron bars & wooden sill
    ctx.set_source_rgba(*hex_rgba("#4A301D"))
    ctx.set_line_width(14.0)
    ctx.rectangle(x0, y0, w, h)
    ctx.stroke()
    ctx.set_line_width(8.0)
    for i in range(1, 6):
        bx = x0 + (w / 6.0) * i
        ctx.move_to(bx, y0)
        ctx.line_to(bx, y0 + h)
        ctx.stroke()
    ctx.set_source_rgba(*hex_rgba("#5C6470"))
    ctx.rectangle(x0 - 22, y0 + h - 4, w + 44, 24)
    ctx.fill()


def draw_pendulum_clock(ctx, cx, cy, hour, minute, t, scale=1.0):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(scale, scale)

    # Swinging pendulum
    pend_ang = math.sin(t * math.pi * 1.0) * 0.18
    ctx.save()
    ctx.translate(0, 120)
    ctx.rotate(pend_ang)
    ctx.set_source_rgba(*hex_rgba("#D4A338"))
    ctx.set_line_width(7.0)
    ctx.move_to(0, 0)
    ctx.line_to(0, 220)
    ctx.stroke()
    ctx.arc(0, 232, 26, 0, math.tau)
    ctx.fill()
    ctx.restore()

    # Clock bezel & face
    ctx.arc(0, 0, 175, 0, math.tau)
    ctx.set_source_rgba(*hex_rgba("#4A2B18"))
    ctx.fill()
    ctx.arc(0, 0, 152, 0, math.tau)
    ctx.set_source_rgba(*hex_rgba("#EDE4D3"))
    ctx.fill()

    # Tick marks
    ctx.set_source_rgba(*hex_rgba("#1A1412"))
    for i in range(12):
        a = (i / 12.0) * math.tau - math.pi / 2
        ctx.set_line_width(6.0 if i % 3 == 0 else 3.0)
        ctx.move_to(math.cos(a) * 124, math.sin(a) * 124)
        ctx.line_to(math.cos(a) * 142, math.sin(a) * 142)
        ctx.stroke()

    # Hour & Minute hands
    m_ang = (minute / 60.0) * math.tau - math.pi / 2
    h_ang = (((hour % 12) + minute / 60.0) / 12.0) * math.tau - math.pi / 2
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_width(9.0)
    ctx.move_to(0, 0)
    ctx.line_to(math.cos(h_ang) * 78, math.sin(h_ang) * 78)
    ctx.stroke()
    ctx.set_line_width(6.0)
    ctx.move_to(0, 0)
    ctx.line_to(math.cos(m_ang) * 116, math.sin(m_ang) * 116)
    ctx.stroke()
    ctx.arc(0, 0, 10, 0, math.tau)
    ctx.fill()
    ctx.restore()


def draw_callout_text(ctx, text, x, y, size=76, color_hex="#FFFFFF", angle_deg=-5.0):
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(math.radians(angle_deg))
    ctx.select_font_face("Noto Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size)
    ext = ctx.text_extents(text)
    tx, ty = -ext.width / 2, ext.height / 2
    # Heavy black comic outline
    ctx.move_to(tx, ty)
    ctx.text_path(text)
    ctx.set_source_rgba(0, 0, 0, 0.95)
    ctx.set_line_width(12.0)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke_preserve()
    ctx.set_source_rgba(*hex_rgba(color_hex))
    ctx.fill()
    ctx.restore()


def draw_chapter_card(ctx, w, h, prev_label, teaser_line, next_title, progress):
    draw_radial_spotlight(ctx, w, h, w / 2, h / 2, inner_hex="#330B0E", outer_hex="#070507", radius=780)
    ctx.select_font_face("Noto Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)

    if prev_label:
        ctx.set_font_size(26)
        a = ease_out(min(1.0, progress * 3.0))
        ctx.set_source_rgba(0.82, 0.78, 0.78, a * 0.75)
        ext = ctx.text_extents(prev_label)
        ctx.move_to(w / 2 - ext.width / 2, h * 0.36)
        ctx.show_text(prev_label)

    if teaser_line and progress > 0.2:
        ctx.set_font_size(34)
        a = ease_out(min(1.0, (progress - 0.2) * 3.0))
        ctx.set_source_rgba(0.95, 0.95, 0.95, a)
        ext = ctx.text_extents(teaser_line)
        ctx.move_to(w / 2 - ext.width / 2, h * 0.45)
        ctx.show_text(teaser_line)

    if next_title and progress > 0.42:
        ctx.set_font_size(64)
        a = ease_out(min(1.0, (progress - 0.42) * 3.2))
        ctx.set_source_rgba(*hex_rgba("#E63946", a))
        ext = ctx.text_extents(next_title)
        ctx.move_to(w / 2 - ext.width / 2, h * 0.58)
        ctx.show_text(next_title)


# ============================================================================
# 7. FAST FFMPEG STREAMING PIPE RENDERER (1080P 30FPS, ZERO TEMP FRAME BLOAT)
# ============================================================================
class FFmpegPipeRenderer:
    def __init__(self, output_mp4, width=1920, height=1080, fps=30, audio_file=None, ass_file=None):
        self.width = width
        self.height = height
        self.fps = fps
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        self.ctx = cairo.Context(self.surface)

        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "bgra",
            "-s", f"{width}x{height}",
            "-r", str(fps),
            "-i", "pipe:0"
        ]
        if audio_file:
            cmd += ["-i", audio_file]
        if ass_file:
            cmd += ["-vf", f"ass={ass_file}"]

        cmd += [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p"
        ]
        if audio_file:
            cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += ["-movflags", "+faststart", output_mp4]

        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def push_frame(self):
        self.surface.flush()
        self.proc.stdin.write(self.surface.get_data())

    def close(self):
        self.proc.stdin.close()
        ret = self.proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg exited with code {ret}")


# ============================================================================
# 8. CAMERA 2D (AUTO-CLAMPED WIDE-STAGE PANNING, ZOOMING & OTS FRAMING)
# ============================================================================
class Camera2D:
    """Smooth 2D virtual camera with automatic stage-edge clamping (zero black edge gaps)."""
    def __init__(
        self, view_w=1920, view_h=1080, x=960.0, y=540.0, zoom=1.0,
        shake_x=0.0, shake_y=0.0, stage_w=2800, stage_h=1080
    ):
        self.view_w = view_w
        self.view_h = view_h
        self.x = x
        self.y = y
        self.zoom = max(0.5, zoom)
        self.shake_x = shake_x
        self.shake_y = shake_y
        self.stage_w = stage_w
        self.stage_h = stage_h
        self.clamp()

    def clamp(self):
        if self.stage_w:
            min_zoom_w = self.view_w / float(self.stage_w)
            if self.zoom < min_zoom_w:
                self.zoom = min_zoom_w
            half_w = (self.view_w / 2.0) / self.zoom
            self.x = max(half_w, min(self.stage_w - half_w, self.x))
        if self.stage_h:
            min_zoom_h = self.view_h / float(self.stage_h)
            if self.zoom < min_zoom_h:
                self.zoom = min_zoom_h
            half_h = (self.view_h / 2.0) / self.zoom
            self.y = max(half_h, min(self.stage_h - half_h, self.y))
        return self

    def pan_to(self, x0, y0, x1, y1, progress, z0=1.0, z1=1.0):
        p = ease_in_out(progress)
        self.x = lerp(x0, x1, p)
        self.y = lerp(y0, y1, p)
        self.zoom = max(0.5, lerp(z0, z1, p))
        return self.clamp()

    def apply(self, ctx):
        self.clamp()
        ctx.save()
        ctx.translate(self.view_w / 2.0 + self.shake_x, self.view_h / 2.0 + self.shake_y)
        ctx.scale(self.zoom, self.zoom)
        ctx.translate(-self.x, -self.y)

    def restore(self, ctx):
        ctx.restore()


# ============================================================================
# 9. TEXTURED WALL GRAIN, WOOD GRAIN & DIRECTIONAL DROP SHADOWS (STYLE B PRO)
# ============================================================================
def draw_wall_texture(ctx, x, y, w, h, seed=1, alpha=0.07):
    """Subtle procedural plaster grain, hairline cracks, and damp stains for Indian room walls."""
    ctx.save()
    ctx.rectangle(x, y, w, h)
    ctx.clip()
    for i in range(20):
        s = (i * 7919 + seed * 104729) % 100000
        wx = x + (s % 1000) / 1000.0 * w
        wy = y + ((s * 3) % 1000) / 1000.0 * h
        rad = 95 + (s % 190)
        pat = cairo.RadialGradient(wx, wy, 10, wx, wy, rad)
        pat.add_color_stop_rgba(0.0, 0.05, 0.04, 0.03, alpha * 1.45)
        pat.add_color_stop_rgba(1.0, 0.05, 0.04, 0.03, 0.0)
        ctx.set_source(pat)
        ctx.arc(wx, wy, rad, 0, math.tau)
        ctx.fill()

    for i in range(150):
        s = (i * 4999 + seed * 31337) % 100000
        px = x + (s % 1000) / 1000.0 * w
        py = y + ((s * 13) % 1000) / 1000.0 * h
        sz = 1.2 + (i % 3) * 0.9
        if i % 2 == 0:
            ctx.set_source_rgba(0.04, 0.03, 0.02, alpha * 1.15)
        else:
            ctx.set_source_rgba(0.95, 0.90, 0.80, alpha * 0.65)
        ctx.arc(px, py, sz, 0, math.tau)
        ctx.fill()
    ctx.restore()


def _draw_wood_grain(ctx, x, y, w, h, horizontal=True, alpha=0.14):
    ctx.save()
    ctx.rectangle(x, y, w, h)
    ctx.clip()
    ctx.set_source_rgba(0.05, 0.03, 0.02, alpha)
    ctx.set_line_width(1.8)
    if horizontal:
        for gy in range(int(y + 10), int(y + h), 14):
            ctx.move_to(x, gy)
            ctx.curve_to(x + w * 0.33, gy + 3, x + w * 0.66, gy - 3, x + w, gy)
            ctx.stroke()
    else:
        for gx in range(int(x + 12), int(x + w), 18):
            ctx.move_to(gx, y)
            ctx.curve_to(gx + 3, y + h * 0.35, gx - 3, y + h * 0.7, gx, y + h)
            ctx.stroke()
    ctx.restore()


def _draw_floor_seam(ctx, w, floor_y):
    """Baseboard trim + ambient occlusion shadow separating wall and floor cleanly."""
    ctx.set_source_rgba(0.08, 0.06, 0.05, 0.85)
    ctx.rectangle(0, floor_y - 16, w, 16)
    ctx.fill()
    pat = cairo.LinearGradient(0, floor_y - 45, 0, floor_y + 55)
    pat.add_color_stop_rgba(0.0, 0.0, 0.0, 0.0, 0.0)
    pat.add_color_stop_rgba(0.45, 0.0, 0.0, 0.0, 0.32)
    pat.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
    ctx.set_source(pat)
    ctx.rectangle(0, floor_y - 45, w, 100)
    ctx.fill()


def draw_wall_shadow(ctx, cx, bottom_y, height=380, width=120, offset_x=32, alpha=0.28):
    """Grounded directional silhouette drop shadow cast behind a puppet onto wall & floor."""
    ctx.save()
    ctx.save()
    ctx.translate(cx + offset_x * 0.35, bottom_y)
    ctx.scale(1.0, 0.22)
    pat = cairo.RadialGradient(0, 0, 8, 0, 0, width * 0.95)
    pat.add_color_stop_rgba(0.0, 0.02, 0.02, 0.03, alpha * 1.35)
    pat.add_color_stop_rgba(1.0, 0.02, 0.02, 0.03, 0.0)
    ctx.set_source(pat)
    ctx.arc(0, 0, width * 0.95, 0, math.tau)
    ctx.fill()
    ctx.restore()

    pat_w = cairo.LinearGradient(cx + offset_x, bottom_y - height, cx + offset_x, bottom_y)
    pat_w.add_color_stop_rgba(0.0, 0.03, 0.02, 0.03, alpha * 0.55)
    pat_w.add_color_stop_rgba(1.0, 0.03, 0.02, 0.03, alpha)
    ctx.set_source(pat_w)
    ctx.move_to(cx + offset_x - width * 0.42, bottom_y)
    ctx.curve_to(
        cx + offset_x - width * 0.55, bottom_y - height * 0.45,
        cx + offset_x - width * 0.38, bottom_y - height * 0.78,
        cx + offset_x, bottom_y - height
    )
    ctx.curve_to(
        cx + offset_x + width * 0.38, bottom_y - height * 0.78,
        cx + offset_x + width * 0.55, bottom_y - height * 0.45,
        cx + offset_x + width * 0.42, bottom_y
    )
    ctx.close_path()
    ctx.fill()
    ctx.restore()


# ============================================================================
# 10. TEXTURED INDIAN ROOM SETS (STYLE B PRO: KITCHEN, COURTYARD, DINING, BEDROOM)
# ============================================================================
def _ink_rect(ctx, x, y, w, h, fill_hex, lw=3.0, alpha=1.0):
    ctx.rectangle(x, y, w, h)
    ctx.set_source_rgba(*hex_rgba(fill_hex, alpha))
    ctx.fill_preserve()
    if lw > 0:
        ctx.set_source_rgba(0.07, 0.06, 0.06, 0.92)
        ctx.set_line_width(lw)
        ctx.stroke()
    else:
        ctx.new_path()


def draw_indian_kitchen_room(ctx, w=2800, h=1080, t=0.0, night=True):
    """Textured Indian home kitchen with backsplash tiles, steel rack, stove, boiling pot & warm bulb."""
    wall_top = "#241E1C" if night else "#6B5E52"
    wall_bot = "#181312" if night else "#52463C"
    pat = cairo.LinearGradient(0, 0, 0, h)
    pat.add_color_stop_rgba(0.0, *hex_rgba(wall_top))
    pat.add_color_stop_rgba(0.75, *hex_rgba(wall_bot))
    pat.add_color_stop_rgba(1.0, *hex_rgba("#100D0D"))
    ctx.set_source(pat)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()
    draw_wall_texture(ctx, 0, 0, w, int(h * 0.72), seed=11, alpha=0.08)

    # Tiled backsplash strip
    tile_y0, tile_h = 340, 290
    ctx.set_source_rgba(*hex_rgba("#38312D" if night else "#8A7E74", 0.78))
    ctx.rectangle(0, tile_y0, w, tile_h)
    ctx.fill()
    ctx.set_source_rgba(0.08, 0.07, 0.07, 0.45)
    ctx.set_line_width(2.0)
    for tx in range(0, w + 90, 90):
        ctx.move_to(tx, tile_y0)
        ctx.line_to(tx, tile_y0 + tile_h)
        ctx.stroke()
    for ty in range(tile_y0, tile_y0 + tile_h + 72, 72):
        ctx.move_to(0, ty)
        ctx.line_to(w, ty)
        ctx.stroke()

    # Overhead hanging kitchen bulb + warm cone
    bulb_x = w * 0.42
    ctx.set_source_rgba(0.08, 0.08, 0.08, 1.0)
    ctx.set_line_width(4.0)
    ctx.move_to(bulb_x, 0)
    ctx.line_to(bulb_x, 125)
    ctx.stroke()
    flicker = 1.0 + 0.03 * math.sin(t * 13.0)
    gpat = cairo.RadialGradient(bulb_x, 145, 10, bulb_x, 380, 700 * flicker)
    gpat.add_color_stop_rgba(0.0, 1.0, 0.84, 0.52, 0.42)
    gpat.add_color_stop_rgba(0.55, 0.95, 0.65, 0.30, 0.14)
    gpat.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
    ctx.set_source(gpat)
    ctx.rectangle(0, 0, w, h)
    ctx.fill()
    ctx.arc(bulb_x, 142, 16, 0, math.tau)
    ctx.set_source_rgba(1.0, 0.94, 0.72, 0.95)
    ctx.fill()

    # Wooden masala shelf + jars
    _ink_rect(ctx, 180, 260, 560, 22, "#4B301E", lw=3.0)
    _draw_wood_grain(ctx, 180, 260, 560, 22, horizontal=True)
    jar_colors = ["#8F3D2E", "#C98A2B", "#4B6B4A", "#9E6B47", "#B84B39"]
    for idx, jc in enumerate(jar_colors):
        jx = 215 + idx * 96
        _ink_rect(ctx, jx, 198, 56, 62, jc, lw=2.8)
        _ink_rect(ctx, jx - 4, 186, 64, 14, "#2C2420", lw=2.5)

    # Steel Bartan Stand (utensil rack with plates)
    _ink_rect(ctx, 1420, 160, 480, 250, "#4E555E", lw=3.5, alpha=0.88)
    for px in range(1455, 1870, 52):
        ctx.arc(px, 235, 34, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba("#9AA3AD", 0.88))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, 2.5)
    for bx in range(1460, 1860, 74):
        _ink_rect(ctx, bx, 330, 46, 56, "#86909B", lw=2.5)

    draw_night_window(ctx, 2340, 320, 360, 320, t, red_eyes_alpha=0.0)

    # Granite Counter Slab + Wood-Grained Lower Cabinets
    _ink_rect(ctx, 0, 630, w, 38, "#1E2126", lw=3.5)
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.08)
    ctx.rectangle(0, 633, w, 5)
    ctx.fill()
    _ink_rect(ctx, 0, 668, w, h - 668, "#2B1E18", lw=3.5)
    for cx in range(120, w, 340):
        _ink_rect(ctx, cx, 695, 290, 330, "#38271F", lw=3.0)
        _draw_wood_grain(ctx, cx, 695, 290, 330, horizontal=False, alpha=0.14)
        ctx.arc(cx + 250, 845, 9, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba("#9A8B7A"))
        ctx.fill()

    # 2-Burner Gas Stove + Boiling Patila with animated steam
    _ink_rect(ctx, 740, 588, 420, 42, "#6C737D", lw=3.0)
    fl = 1.0 + 0.12 * math.sin(t * 16.0)
    ctx.set_source_rgba(0.25, 0.65, 1.0, 0.85)
    ctx.arc(860, 584, 24 * fl, math.pi, 0)
    ctx.fill()
    _ink_rect(ctx, 795, 496, 130, 88, "#8F99A3", lw=3.2)
    for i in range(3):
        sy = 485 - ((t * 48 + i * 42) % 130)
        sx = 835 + i * 24 + math.sin(t * 2.5 + i) * 12
        sa = max(0.0, 0.32 * (1.0 - (485 - sy) / 130.0))
        ctx.set_source_rgba(0.90, 0.92, 0.96, sa)
        ctx.arc(sx, sy, 14 + (485 - sy) * 0.08, 0, math.tau)
        ctx.fill()


def draw_indian_courtyard(ctx, w=2800, h=1080, t=0.0, night=True):
    """Textured Indian aangan (courtyard) with night sky, swaying neem tree, charpai, tulsi diya & doorway."""
    pat = cairo.LinearGradient(0, 0, 0, 540)
    pat.add_color_stop_rgba(0.0, *hex_rgba("#090E1F" if night else "#5E7B9C"))
    pat.add_color_stop_rgba(1.0, *hex_rgba("#18223A" if night else "#9BB2C7"))
    ctx.set_source(pat)
    ctx.rectangle(0, 0, w, 540)
    ctx.fill()

    # Full moon + soft lunar halo
    mhalo = cairo.RadialGradient(w * 0.72, 165, 40, w * 0.72, 165, 220)
    mhalo.add_color_stop_rgba(0.0, 0.82, 0.88, 1.0, 0.28)
    mhalo.add_color_stop_rgba(1.0, 0.82, 0.88, 1.0, 0.0)
    ctx.set_source(mhalo)
    ctx.arc(w * 0.72, 165, 220, 0, math.tau)
    ctx.fill()
    ctx.arc(w * 0.72, 165, 68, 0, math.tau)
    ctx.set_source_rgba(*hex_rgba("#DDE6F5", 0.92))
    ctx.fill()

    # Swaying neem tree silhouette behind compound wall
    sway = math.sin(t * 1.2) * 10.0
    ctx.set_source_rgba(*hex_rgba("#0B1018", 0.95))
    ctx.rectangle(1780, 180, 52, 320)
    ctx.fill()
    for ox, oy, r in [(1740, 180, 118), (1850, 150, 134), (1950, 210, 102), (1665, 240, 94)]:
        ctx.arc(ox + sway, oy, r, 0, math.tau)
        ctx.fill()

    # Compound plastered wall + coping ledge
    _ink_rect(ctx, 0, 360, w, 360, "#3D322B" if night else "#8E7A69", lw=4.0)
    _ink_rect(ctx, 0, 348, w, 18, "#4D4037" if night else "#9C8977", lw=3.0)
    draw_wall_texture(ctx, 0, 360, w, 360, seed=23, alpha=0.09)

    # Courtyard floor (flagstone / cement aangan)
    _ink_rect(ctx, 0, 720, w, h - 720, "#231E1C" if night else "#6B6058", lw=3.5)
    _draw_floor_seam(ctx, w, 720)
    ctx.set_source_rgba(0.06, 0.05, 0.05, 0.35)
    ctx.set_line_width(2.2)
    for fx in range(0, w, 240):
        ctx.move_to(fx, 720)
        ctx.line_to(fx - 90, h)
        ctx.stroke()

    # Arched wooden verandah doorway (left) with wood grain
    _ink_rect(ctx, 220, 310, 280, 410, "#2D1C12", lw=4.0)
    _ink_rect(ctx, 250, 340, 220, 380, "#1E130D", lw=3.5)
    _draw_wood_grain(ctx, 250, 340, 220, 380, horizontal=False, alpha=0.22)

    # Tulsi pot + flickering evening diya
    _ink_rect(ctx, 1260, 585, 120, 135, "#783E2A", lw=3.5)
    _ink_rect(ctx, 1245, 565, 150, 24, "#8E4B32", lw=3.5)
    ctx.set_source_rgba(*hex_rgba("#234229"))
    for lx, ly in [(1320, 535), (1295, 548), (1345, 548), (1320, 515)]:
        ctx.arc(lx + sway * 0.25, ly, 24, 0, math.tau)
        ctx.fill()
    draw_flickering_diya(ctx, 1320, 565, t, scale=0.85, ink_outline=True)

    # Woven wooden Charpai (cot)
    _ink_rect(ctx, 1860, 680, 480, 36, "#5C3A21", lw=3.5)
    _draw_wood_grain(ctx, 1860, 680, 480, 36, horizontal=True)
    for leg_x in (1880, 2305):
        _ink_rect(ctx, leg_x, 716, 22, 120, "#4A2E1A", lw=3.2)


def draw_indian_dining_room(ctx, w=2800, h=1080, t=0.0, night=True, layer="all"):
    """
    Textured Indian dining room with foreground/background layering!
    Use layer="bg" -> draw seated/standing puppets -> layer="fg" so characters sit BEHIND the table.
    """
    if layer in ("all", "bg"):
        _ink_rect(ctx, 0, 0, w, 740, "#2D2520" if night else "#7A6B5C", lw=0.0)
        draw_wall_texture(ctx, 0, 0, w, 740, seed=37, alpha=0.08)
        _ink_rect(ctx, 0, 740, w, h - 740, "#1B1614", lw=3.5)
        _draw_floor_seam(ctx, w, 740)

        # Warm overhead dining pendant lamp
        lx = w * 0.5
        ctx.set_source_rgba(0.08, 0.08, 0.08, 1.0)
        ctx.set_line_width(4.0)
        ctx.move_to(lx, 0)
        ctx.line_to(lx, 170)
        ctx.stroke()
        ctx.move_to(lx - 64, 210)
        ctx.line_to(lx - 22, 165)
        ctx.line_to(lx + 22, 165)
        ctx.line_to(lx + 64, 210)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba("#4A2E20"))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, 3.5)

        lpat = cairo.RadialGradient(lx, 220, 15, lx, 520, 840)
        lpat.add_color_stop_rgba(0.0, 1.0, 0.85, 0.52, 0.42)
        lpat.add_color_stop_rgba(0.6, 0.95, 0.68, 0.32, 0.14)
        lpat.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
        ctx.set_source(lpat)
        ctx.rectangle(0, 0, w, h)
        ctx.fill()

        # Framed wall photo & wall clock
        _ink_rect(ctx, 640, 200, 170, 210, "#4B3220", lw=3.5)
        _ink_rect(ctx, 660, 220, 130, 170, "#5C544B", lw=2.5)
        draw_pendulum_clock(ctx, 2080, 290, 10, 45, t, scale=0.68)

    if layer in ("all", "fg"):
        # Wooden Dining Table (foreground layer so puppets sit/stand cleanly behind it)
        _ink_rect(ctx, 620, 690, 1560, 46, "#4E301D", lw=4.0)
        _draw_wood_grain(ctx, 620, 690, 1560, 46, horizontal=True, alpha=0.18)
        ctx.set_source_rgba(1.0, 0.92, 0.78, 0.12)
        ctx.rectangle(624, 694, 1552, 6)
        ctx.fill()
        for tx in (690, 2080):
            _ink_rect(ctx, tx, 736, 36, 320, "#3A2214", lw=3.5)
        for plate_x in (920, 1400, 1860):
            ctx.save()
            ctx.translate(plate_x, 686)
            ctx.scale(1.0, 0.25)
            ctx.arc(0, 0, 74, 0, math.tau)
            ctx.set_source_rgba(*hex_rgba("#9CA6B0"))
            ctx.fill_preserve()
            _stroke_if_ink(ctx, True, 3.0)
            ctx.restore()
        _ink_rect(ctx, 1560, 608, 46, 82, "#A4AEB8", lw=3.0)


def draw_indian_bedroom(ctx, w=2800, h=1080, t=0.0, night=True):
    """Textured Indian bedroom with wooden bed, pillow folds, moonlight window beam, curtain & bedside lamp."""
    _ink_rect(ctx, 0, 0, w, 760, "#1B1E28" if night else "#6B6770", lw=0.0)
    draw_wall_texture(ctx, 0, 0, w, 760, seed=53, alpha=0.09)
    _ink_rect(ctx, 0, 760, w, h - 760, "#141318", lw=3.5)
    _draw_floor_seam(ctx, w, 760)

    # Night window + swaying side curtain + angled moonlight shaft
    draw_night_window(ctx, 1980, 320, 380, 340, t, red_eyes_alpha=0.0)
    sway_c = math.sin(t * 1.6) * 8.0
    ctx.move_to(1775, 145)
    ctx.line_to(1855, 145)
    ctx.curve_to(1845 + sway_c, 360, 1870 + sway_c, 520, 1840 + sway_c, 640)
    ctx.line_to(1770 + sway_c * 0.5, 640)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba("#4A3B48", 0.92))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, True, 3.0)

    mpat = cairo.LinearGradient(1980, 260, 1460, 960)
    mpat.add_color_stop_rgba(0.0, 0.72, 0.84, 1.0, 0.16)
    mpat.add_color_stop_rgba(1.0, 0.72, 0.84, 1.0, 0.0)
    ctx.set_source(mpat)
    ctx.move_to(1790, 490)
    ctx.line_to(2170, 490)
    ctx.line_to(1840, 1080)
    ctx.line_to(1220, 1080)
    ctx.close_path()
    ctx.fill()

    # Wooden bed headboard (with wood grain) + mattress + quilt + pillows
    _ink_rect(ctx, 480, 470, 560, 220, "#432818", lw=4.0)
    _draw_wood_grain(ctx, 480, 470, 560, 220, horizontal=True, alpha=0.2)
    _ink_rect(ctx, 440, 670, 820, 145, "#6E3538", lw=3.8)
    # Quilt fold highlight
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.08)
    ctx.rectangle(444, 674, 812, 18)
    ctx.fill()
    for px in (510, 730):
        _ink_rect(ctx, px, 620, 190, 62, "#C9C0B5", lw=3.0)
        ctx.set_source_rgba(0, 0, 0, 0.16)
        ctx.set_line_width(2.2)
        ctx.move_to(px + 25, 650)
        ctx.curve_to(px + 75, 660, px + 115, 660, px + 165, 650)
        ctx.stroke()

    # Bedside table + dim warm lamp
    _ink_rect(ctx, 1320, 640, 180, 180, "#3C2416", lw=3.5)
    _draw_wood_grain(ctx, 1320, 640, 180, 180, horizontal=True)
    _ink_rect(ctx, 1396, 560, 24, 80, "#5B4A3E", lw=3.0)
    ctx.move_to(1360, 560)
    ctx.line_to(1382, 495)
    ctx.line_to(1434, 495)
    ctx.line_to(1456, 560)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba("#C89B54"))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, True, 3.0)
    lpat = cairo.RadialGradient(1408, 540, 10, 1408, 540, 320)
    lpat.add_color_stop_rgba(0.0, 1.0, 0.80, 0.42, 0.38)
    lpat.add_color_stop_rgba(1.0, 0.0, 0.0, 0.0, 0.0)
    ctx.set_source(lpat)
    ctx.arc(1408, 540, 320, 0, math.tau)
    ctx.fill()


# ============================================================================
# 11. STYLE B PRO: FULL-BODY 3/4 SIDE-ANGLED ORGANIC ARTICULATED PUPPET RIG
# ============================================================================
def _draw_two_segment_arm(ctx, sx, sy, upper_deg, fore_deg, skin, sleeve, ink_lw=3.2, prop="none", t=0.0):
    """Organic 2-segment hinged arm (curved shoulder -> rounded elbow -> tapered forearm -> hand + prop)."""
    ctx.save()
    ctx.translate(sx, sy)
    ctx.rotate(math.radians(upper_deg))

    # Upper arm (curved organic sleeve)
    ctx.move_to(-13, 0)
    ctx.curve_to(-14, 24, -12, 54, -10, 74)
    ctx.curve_to(-4, 79, 4, 79, 10, 74)
    ctx.curve_to(12, 54, 14, 24, 13, 0)
    ctx.curve_to(8, -10, -8, -10, -13, 0)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(sleeve))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, True, ink_lw)

    # Elbow hinge -> Tapered organic forearm
    ctx.translate(0, 72)
    ctx.rotate(math.radians(fore_deg))
    ctx.move_to(-9, 0)
    ctx.curve_to(-10, 22, -8, 48, -6.5, 68)
    ctx.line_to(6.5, 68)
    ctx.curve_to(8, 48, 10, 22, 9, 0)
    ctx.curve_to(5, -6, -5, -6, -9, 0)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, True, ink_lw)

    # Organic palm + subtle thumb silhouette
    ctx.translate(0, 70)
    ctx.move_to(-7, -2)
    ctx.curve_to(-10, 8, -6, 18, 2, 18)
    ctx.curve_to(10, 18, 13, 10, 10, 2)
    ctx.curve_to(13, -2, 10, -7, 4, -5)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, True, ink_lw * 0.85)

    # Held prop
    if prop == "ladle":
        ctx.set_source_rgba(*hex_rgba("#9AA4B0"))
        ctx.set_line_width(5.0)
        ctx.move_to(0, 4)
        ctx.line_to(58, 14)
        ctx.stroke()
        ctx.arc(64, 16, 12, 0, math.tau)
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, 2.5)
    elif prop == "phone":
        _ink_rect(ctx, -4, -24, 18, 34, "#1C2430", lw=2.5)
        ctx.set_source_rgba(0.65, 0.85, 1.0, 0.75)
        ctx.rectangle(-1, -20, 12, 24)
        ctx.fill()
    elif prop == "diya":
        draw_flickering_diya(ctx, 18, 4, t, scale=0.45, ink_outline=True)
    elif prop == "plate":
        ctx.save()
        ctx.translate(28, 0)
        ctx.scale(1.0, 0.28)
        ctx.arc(0, 0, 38, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba("#A2ACB6"))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, True, 2.8)
        ctx.restore()
    elif prop == "lantern":
        draw_swinging_lantern(ctx, 8, 8, t, scale=0.65, ink_outline=True)

    ctx.restore()


def draw_full_body_puppet_34(
    ctx, x, y, scale=1.0, t=0.0,
    facing="right",            # "right" | "left"
    posture="standing",        # "standing" | "sitting" | "walking" | "leaning"
    pose="idle",               # "idle" | "talking" | "cooking" | "arms_folded" | "pointing" | "blessing" | "holding_phone" | "holding_diya" | "scared_hands"
    prop="none",               # "none" | "ladle" | "phone" | "diya" | "plate" | "lantern"
    skin="#B88262",
    hair="#171415",
    hair_style="long_loose",   # "long_loose" | "bun" | "braid" | "bob_cut" | "hooded_saree" | "short_male" | "parted_male" | "curly_male" | "balding_elder" | "turban" | "cap_worker"
    outfit="#7B2D36",
    outfit_accent="#D4A44C",
    lower_outfit="#2B2C38",
    outfit_style="plain",      # "plain" | "collared_shirt" | "kurta_placket" | "jacket" | "saree" | "salwar_dupatta"
    face_shape="oval",         # "oval" | "round" | "square" | "long" | "sharp"
    body_build="average",      # "average" | "slim" | "broad" | "stout"
    beard_style="none",        # "none" | "stubble" | "full_beard" | "goatee" | "elder_beard"
    mustache_style="none",     # "none" | "thin" | "handlebar" | "thick"
    glasses_style="none",      # "none" | "round" | "square" | "half_rim"
    bindi_color=None,
    tilak=False,
    glasses=False,
    mustache=False,
    mouth_state="closed",      # "closed" | "half" | "open"
    emotion="neutral",         # "neutral" | "scared" | "angry" | "sad" | "human_villain" | "sinister" | "possessed"
    red_eyes=False,
    sweat=False,
    tears=False,
    walk_phase=0.0,
    blink_offset=0.0,
    cast_shadow=True,
    shadow_offset_x=34,
    ink_outline=True
):
    """
    v10 Full-Body 3/4 Cutout Puppet (DEFAULT):
    Supports full procedural Character DNA (5 face shapes, 4 body builds, 11 Indian hairstyles,
    5 beard styles, 4 mustache styles, 4 glasses styles, 6 outfit styles, ink or lineless mode)
    so every story and every subscriber gets 100% unique, monetization-safe full-body characters.
    Anchor (x, y) is always ground/floor level (feet rest at y=0 even when sitting).
    """
    # Backward-compatible boolean mappings
    if glasses and glasses_style == "none":
        glasses_style = "round"
    if mustache and mustache_style == "none":
        mustache_style = "thin"

    is_female = hair_style in ("long_loose", "bun", "braid", "bob_cut", "hooded_saree")
    if outfit_style == "plain" and is_female:
        outfit_style = "saree"

    # Body build scaling multipliers
    build_w = {"slim": 0.86, "average": 1.0, "broad": 1.15, "stout": 1.24}.get(body_build, 1.0)
    head_sx, head_sy = {
        "oval": (1.0, 1.0),
        "round": (1.09, 0.96),
        "square": (1.06, 0.99),
        "long": (0.91, 1.10),
        "sharp": (0.94, 1.04),
    }.get(face_shape, (1.0, 1.0))

    if cast_shadow:
        draw_wall_shadow(
            ctx, x, y,
            height=(345 if posture == "sitting" else 440) * scale,
            width=115 * build_w * scale,
            offset_x=shadow_offset_x * scale,
            alpha=0.26
        )

    breath = math.sin(t * 2.2) * 2.5
    blinking = is_blinking(t, offset=blink_offset)
    ink_lw = 3.2 if ink_outline else 0.0

    talk_wave = math.sin(t * 5.2) * 10.0 if mouth_state != "closed" else 0.0
    if pose == "cooking":
        back_u, back_f = -26, -34
        front_u, front_f = -38 + math.sin(t * 4.5) * 8.0, -52 + math.cos(t * 4.5) * 10.0
        if prop == "none":
            prop = "ladle"
    elif pose == "arms_folded":
        back_u, back_f = -12, 72
        front_u, front_f = 12, -88
    elif pose == "pointing":
        back_u, back_f = 22, -12
        front_u, front_f = -74, -12
    elif pose == "blessing":
        back_u, back_f = 22, -12
        front_u, front_f = -56, -42
    elif pose == "holding_phone":
        back_u, back_f = 24, -10
        front_u, front_f = -24, -84
        if prop == "none":
            prop = "phone"
    elif pose == "holding_diya":
        back_u, back_f = 22, -12
        front_u, front_f = -34, -56
        if prop == "none":
            prop = "diya"
    elif pose == "scared_hands":
        back_u, back_f = 8, -112
        front_u, front_f = 14, -124
    elif pose == "talking":
        back_u, back_f = 20, -24 - talk_wave * 0.5
        front_u, front_f = -18 + talk_wave * 0.6, -54 - talk_wave
    else:  # idle
        sway_a = math.sin(walk_phase) * 20.0 if posture == "walking" else math.sin(t * 1.4) * 3.0
        back_u, back_f = 22 - sway_a, -10
        front_u, front_f = 14 + sway_a, -14

    ctx.save()
    ctx.translate(x, y)
    ctx.scale(-scale if facing == "left" else scale, scale)

    hip_y = -150 if posture == "sitting" else -195
    torso_tilt = 0.08 if posture == "leaning" else 0.0

    # 1. Legs / Lower garment (grounded cleanly at y=0 for BOTH standing & sitting!)
    if posture == "sitting":
        ctx.move_to(-26 * build_w, hip_y)
        ctx.line_to(56, hip_y + 10)
        ctx.line_to(62, -10)
        ctx.line_to(26, -10)
        ctx.line_to(20, hip_y + 42)
        ctx.line_to(-28 * build_w, hip_y + 34)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(lower_outfit))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
        ctx.arc(52, -4, 15, math.pi, 0)
        ctx.set_source_rgba(*hex_rgba("#241C19" if not is_female else skin))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, 2.8)
    else:
        leg_swing = math.sin(walk_phase) * 18.0 if posture == "walking" else 0.0
        if is_female and outfit_style in ("saree", "salwar_dupatta"):
            ctx.move_to(-32 * build_w, hip_y)
            ctx.line_to(30 * build_w, hip_y)
            ctx.curve_to(38 * build_w, hip_y * 0.45, 42 * build_w + leg_swing * 0.3, -45, 44 * build_w + leg_swing * 0.4, -12)
            ctx.line_to(-40 * build_w - leg_swing * 0.4, -12)
            ctx.curve_to(-38 * build_w, -45, -36 * build_w, hip_y * 0.45, -32 * build_w, hip_y)
            ctx.close_path()
            ctx.set_source_rgba(*hex_rgba(lower_outfit))
            ctx.fill_preserve()
            _stroke_if_ink(ctx, ink_outline, ink_lw)
            if outfit_accent:
                ctx.set_source_rgba(*hex_rgba(outfit_accent))
                ctx.rectangle(-38 * build_w, -28, 78 * build_w, 12)
                ctx.fill()
            for fx in (-12, 16):
                ctx.arc(fx, -6, 11, math.pi, 0)
                ctx.set_source_rgba(*hex_rgba(skin))
                ctx.fill_preserve()
                _stroke_if_ink(ctx, ink_outline, 2.5)
        else:
            for side, ang in [(-1, leg_swing), (1, -leg_swing)]:
                ctx.save()
                ctx.translate(side * 12 * build_w, hip_y + 10)
                ctx.rotate(math.radians(ang))
                lw_leg = 13 * min(1.15, build_w)
                ctx.move_to(-lw_leg, 0)
                ctx.line_to(lw_leg, 0)
                ctx.line_to(lw_leg * 0.85, 174)
                ctx.line_to(-lw_leg * 0.85, 174)
                ctx.close_path()
                ctx.set_source_rgba(*hex_rgba(lower_outfit))
                ctx.fill_preserve()
                _stroke_if_ink(ctx, ink_outline, ink_lw)
                ctx.arc(6, 178, 14, math.pi, 0)
                ctx.set_source_rgba(*hex_rgba("#241C19"))
                ctx.fill_preserve()
                _stroke_if_ink(ctx, ink_outline, 2.8)
                ctx.restore()

    # 2. Upper body pivot
    ctx.save()
    ctx.translate(0, hip_y + breath)
    ctx.rotate(torso_tilt)

    # Back arm (behind torso)
    _draw_two_segment_arm(ctx, 18 * build_w, -118, back_u, back_f, skin, outfit, ink_lw=ink_lw, prop="none", t=t)

    # Back hair drape (long_loose or braid)
    if hair_style == "long_loose":
        ctx.move_to(-12, -218)
        ctx.curve_to(-56, -185, -62, -95, -42, -25)
        ctx.curve_to(-22, -45, -14, -120, 4, -185)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
    elif hair_style == "braid":
        for bi in range(6):
            by = -182 + bi * 22
            bx = -34 - (bi % 2) * 5
            ctx.arc(bx, by, 13 - bi * 0.8, 0, math.tau)
            ctx.set_source_rgba(*hex_rgba(hair))
            ctx.fill_preserve()
            _stroke_if_ink(ctx, ink_outline, 2.4)
        if outfit_accent:
            ctx.set_source_rgba(*hex_rgba(outfit_accent))
            ctx.arc(-36, -54, 6, 0, math.tau)
            ctx.fill()

    # Torso (organic curved 3/4 shoulders & waist scaled by body_build)
    tw = 32 * build_w
    ctx.move_to(-tw, -128)
    ctx.curve_to(-tw * 0.82, -142, tw * 0.52, -142, tw * 0.94, -126)
    ctx.curve_to(tw * 1.08, -92, tw * 0.94, -40, tw, 8)
    ctx.line_to(-tw, 8)
    ctx.curve_to(-tw * 0.94, -40, -tw * 1.12, -92, -tw, -128)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(outfit))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink_outline, ink_lw)

    # Subtle side torso shading for 2.5D cutout depth
    ctx.set_source_rgba(0, 0, 0, 0.14)
    ctx.move_to(-tw, -126)
    ctx.curve_to(-tw * 0.5, -126, -tw * 0.38, -55, -tw * 0.5, 6)
    ctx.line_to(-tw, 6)
    ctx.close_path()
    ctx.fill()

    # Outfit details (collared_shirt, kurta_placket, jacket, saree/dupatta)
    if outfit_style == "collared_shirt":
        ctx.set_source_rgba(*hex_rgba(outfit_accent or "#E8E8E8", 0.92))
        ctx.move_to(-14, -138)
        ctx.line_to(4, -112)
        ctx.line_to(20, -136)
        ctx.close_path()
        ctx.fill()
        ctx.set_source_rgba(0, 0, 0, 0.28)
        ctx.set_line_width(2.4)
        ctx.move_to(6, -112)
        ctx.line_to(8, 4)
        ctx.stroke()
    elif outfit_style == "kurta_placket":
        ctx.set_source_rgba(*hex_rgba(outfit_accent or "#D4A44C", 0.88))
        ctx.rectangle(0, -134, 14, 58)
        ctx.fill()
    elif outfit_style == "jacket":
        ctx.set_source_rgba(*hex_rgba(outfit_accent or "#1C212B", 0.92))
        ctx.move_to(-6, -134)
        ctx.line_to(16, -134)
        ctx.line_to(14, 6)
        ctx.line_to(-4, 6)
        ctx.close_path()
        ctx.fill()
    elif outfit_accent and is_female:
        ctx.move_to(-tw * 0.88, -130)
        ctx.line_to(-6, -134)
        ctx.line_to(tw, -22)
        ctx.line_to(tw * 0.44, -10)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(outfit_accent, 0.9))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, 2.4)

    # Slender realistic neck + chin shadow
    ctx.rectangle(-10, -172, 22, 42)
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink_outline, 2.6)
    ctx.set_source_rgba(0, 0, 0, 0.22)
    ctx.rectangle(-10, -172, 22, 12)
    ctx.fill()

    # 3. 3/4 Side-Angled Head (scaled by face_shape)
    ctx.save()
    ctx.translate(4, -206)
    ctx.scale(head_sx, head_sy)

    if hair_style == "hooded_saree":
        ctx.move_to(-44, 58)
        ctx.curve_to(-56, -45, -24, -64, 18, -56)
        ctx.curve_to(44, -48, 38, 18, 22, 56)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(outfit))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)

    # Head silhouette with face_shape jawline nuances
    jaw_y = 46 if face_shape != "square" else 42
    chin_x = 8 if face_shape == "sharp" else 4
    ctx.move_to(-4, -50)
    ctx.curve_to(32, -50, 44, -20, 42, 4)
    ctx.curve_to(40, 28, 26, jaw_y, chin_x, jaw_y)
    ctx.curve_to(-22, jaw_y, -38, 24, -40, -6)
    ctx.curve_to(-42, -34, -28, -50, -4, -50)
    ctx.close_path()
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink_outline, ink_lw)

    # Ear
    ctx.arc(-34, 2, 10, 0, math.tau)
    ctx.set_source_rgba(*hex_rgba(skin))
    ctx.fill_preserve()
    _stroke_if_ink(ctx, ink_outline, 2.6)

    # 11 Distinct Indian Hairstyles & Headwear
    if hair_style == "bun":
        ctx.arc(-44, -14, 18, 0, math.tau)
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
    if hair_style == "turban":
        ctx.move_to(-46, -12)
        ctx.curve_to(-52, -58, -10, -74, 24, -62)
        ctx.curve_to(48, -52, 48, -22, 36, -14)
        ctx.curve_to(12, -26, -18, -24, -46, -12)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(outfit_accent or "#B83B28"))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
        ctx.set_source_rgba(0, 0, 0, 0.22)
        ctx.set_line_width(2.4)
        ctx.move_to(-34, -36)
        ctx.curve_to(-4, -52, 22, -46, 38, -28)
        ctx.stroke()
    elif hair_style == "cap_worker":
        ctx.move_to(-42, -16)
        ctx.curve_to(-42, -54, 18, -62, 38, -24)
        ctx.line_to(56, -16)
        ctx.line_to(-42, -14)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(outfit_accent or "#2E4057"))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
    elif hair_style == "balding_elder":
        ctx.move_to(-42, 4)
        ctx.curve_to(-46, -24, -30, -34, -16, -22)
        ctx.curve_to(-24, -10, -28, 2, -42, 4)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
    elif hair_style == "curly_male":
        for cx_c, cy_c, cr in [(-32, -26, 15), (-18, -44, 17), (4, -48, 17), (24, -42, 15), (34, -26, 12)]:
            ctx.arc(cx_c, cy_c, cr, 0, math.tau)
            ctx.set_source_rgba(*hex_rgba(hair))
            ctx.fill_preserve()
            _stroke_if_ink(ctx, ink_outline, 2.4)
    elif hair_style == "bob_cut":
        ctx.move_to(-44, 24)
        ctx.curve_to(-50, -44, -18, -62, 16, -54)
        ctx.curve_to(40, -48, 44, -24, 36, -14)
        ctx.curve_to(18, -30, -6, -32, -22, -14)
        ctx.curve_to(-28, 2, -28, 18, -44, 24)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
    elif hair_style != "hooded_saree":
        ctx.move_to(-40, -6)
        ctx.curve_to(-46, -46, -16, -60, 14, -54)
        ctx.curve_to(38, -48, 44, -28, 38, -16)
        ctx.curve_to(24, -30, 2, -34, -18, -24)
        ctx.curve_to(-28, -18, -32, -8, -40, -6)
        ctx.close_path()
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, ink_lw)
        if hair_style == "parted_male":
            ctx.set_source_rgba(*hex_rgba(skin, 0.7))
            ctx.set_line_width(2.6)
            ctx.move_to(-6, -48)
            ctx.line_to(10, -28)
            ctx.stroke()
        else:
            ctx.set_source_rgba(1.0, 1.0, 1.0, 0.14)
            ctx.set_line_width(3.0)
            ctx.move_to(-18, -44)
            ctx.curve_to(0, -50, 16, -46, 26, -34)
            ctx.stroke()

    if bindi_color:
        ctx.set_source_rgba(*hex_rgba(bindi_color))
        ctx.arc(20, -22, 3.6, 0, math.tau)
        ctx.fill()
    if tilak:
        ctx.set_source_rgba(0.92, 0.92, 0.92, 0.92)
        ctx.set_line_width(2.2)
        for ty in (-26, -22, -18):
            ctx.move_to(10, ty)
            ctx.line_to(30, ty)
            ctx.stroke()

    # Eyes
    for ex, erx in [(4, 9.5), (30, 7.2)]:
        ey = -6
        if blinking and not red_eyes:
            ctx.set_source_rgba(0.10, 0.07, 0.06, 0.92)
            ctx.set_line_width(2.8)
            ctx.move_to(ex - erx, ey)
            ctx.line_to(ex + erx, ey)
            ctx.stroke()
        else:
            ctx.save()
            ctx.translate(ex, ey)
            ctx.scale(1.0, 0.78 if emotion != "scared" else 0.98)
            ctx.arc(0, 0, erx, 0, math.tau)
            ctx.set_source_rgba(0.08, 0.04, 0.05, 1.0) if (red_eyes or emotion == "possessed") else ctx.set_source_rgba(0.96, 0.95, 0.92, 1.0)
            ctx.fill_preserve()
            _stroke_if_ink(ctx, ink_outline, 2.0)
            ctx.restore()

            if red_eyes or emotion == "possessed":
                ctx.set_source_rgba(1.0, 0.16, 0.16, 0.95)
                ctx.arc(ex + 2, ey, 4.5, 0, math.tau)
                ctx.fill()
            else:
                ctx.set_source_rgba(0.10, 0.07, 0.06, 1.0)
                ctx.arc(ex + 2.5, ey, 4.2 if emotion != "scared" else 3.0, 0, math.tau)
                ctx.fill()
                ctx.set_source_rgba(1.0, 1.0, 1.0, 0.9)
                ctx.arc(ex + 1.2, ey - 1.5, 1.4, 0, math.tau)
                ctx.fill()

        if emotion == "human_villain" and not blinking:
            ctx.set_source_rgba(*hex_rgba(skin, 0.95))
            ctx.rectangle(ex - erx - 1, ey - erx, erx * 2 + 2, erx * 0.55)
            ctx.fill()
            ctx.set_source_rgba(0.10, 0.07, 0.06, 0.9)
            ctx.set_line_width(2.2)
            ctx.move_to(ex - erx, ey - erx * 0.45)
            ctx.line_to(ex + erx, ey - erx * 0.45)
            ctx.stroke()

        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.set_line_width(3.0)
        if emotion in ("angry", "sinister", "human_villain"):
            ctx.move_to(ex - erx, ey - 14)
            ctx.line_to(ex + erx, ey - 10)
        elif emotion in ("scared", "sad"):
            ctx.move_to(ex - erx, ey - 10)
            ctx.line_to(ex + erx, ey - 15)
        else:
            ctx.move_to(ex - erx, ey - 13)
            ctx.line_to(ex + erx, ey - 13)
        ctx.stroke()

    # Glasses (3 distinct frame styles)
    if glasses_style == "round":
        ctx.set_source_rgba(0.12, 0.12, 0.12, 0.95)
        ctx.set_line_width(2.4)
        ctx.new_sub_path(); ctx.arc(4, -6, 12, 0, math.tau)
        ctx.new_sub_path(); ctx.arc(30, -6, 10, 0, math.tau)
        ctx.stroke()
    elif glasses_style == "square":
        ctx.set_source_rgba(0.10, 0.10, 0.12, 0.95)
        ctx.set_line_width(2.6)
        ctx.rectangle(-9, -16, 25, 19)
        ctx.rectangle(20, -16, 20, 19)
        ctx.stroke()
    elif glasses_style == "half_rim":
        ctx.set_source_rgba(0.14, 0.12, 0.10, 0.95)
        ctx.set_line_width(3.0)
        ctx.move_to(-8, -14); ctx.line_to(16, -14)
        ctx.move_to(20, -14); ctx.line_to(39, -14)
        ctx.stroke()

    # Nose
    ctx.set_source_rgba(0.12, 0.08, 0.06, 0.65)
    ctx.set_line_width(2.4)
    ctx.move_to(22, -4)
    ctx.line_to(28, 10)
    ctx.line_to(18, 12)
    ctx.stroke()

    # Beard styles (behind mouth)
    if beard_style == "stubble":
        ctx.set_source_rgba(*hex_rgba(hair, 0.28))
        ctx.move_to(-12, 16)
        ctx.curve_to(4, 48, 30, 44, 38, 18)
        ctx.curve_to(26, 30, 4, 32, -12, 16)
        ctx.close_path()
        ctx.fill()
    elif beard_style == "full_beard":
        ctx.set_source_rgba(*hex_rgba(hair, 0.95))
        ctx.move_to(-18, 12)
        ctx.curve_to(-14, 48, 28, 54, 40, 22)
        ctx.curve_to(34, 32, 10, 36, -18, 12)
        ctx.close_path()
        ctx.fill()
    elif beard_style == "goatee":
        ctx.set_source_rgba(*hex_rgba(hair, 0.95))
        ctx.move_to(8, 30)
        ctx.curve_to(14, 48, 28, 48, 32, 30)
        ctx.close_path()
        ctx.fill()
    elif beard_style == "elder_beard":
        ctx.set_source_rgba(*hex_rgba(hair, 0.96))
        ctx.move_to(-16, 12)
        ctx.curve_to(-12, 62, 32, 68, 40, 20)
        ctx.close_path()
        ctx.fill()

    # Mustache styles
    if mustache_style == "thin":
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.move_to(6, 18)
        ctx.curve_to(16, 14, 28, 16, 34, 20)
        ctx.line_to(6, 22)
        ctx.close_path()
        ctx.fill()
    elif mustache_style == "thick":
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.move_to(2, 17)
        ctx.curve_to(16, 11, 30, 14, 36, 21)
        ctx.line_to(2, 25)
        ctx.close_path()
        ctx.fill()
    elif mustache_style == "handlebar":
        ctx.set_source_rgba(*hex_rgba(hair))
        ctx.set_line_width(4.2)
        ctx.move_to(0, 16)
        ctx.curve_to(10, 23, 28, 22, 38, 15)
        ctx.stroke()

    # Mouth (30fps audio lip-sync)
    my = 24
    if emotion == "human_villain" and mouth_state == "closed":
        ctx.set_source_rgba(0.16, 0.06, 0.06, 0.95)
        ctx.set_line_width(2.8)
        ctx.move_to(8, my + 2)
        ctx.curve_to(18, my + 3, 24, my, 30, my - 4)
        ctx.stroke()
    elif emotion == "sinister":
        ctx.move_to(4, my)
        ctx.curve_to(16, my + 14, 26, my + 12, 34, my - 2)
        ctx.set_source_rgba(0.08, 0.02, 0.03, 1.0)
        ctx.fill()
    elif mouth_state == "open":
        ctx.save()
        ctx.translate(18, my + 2)
        ctx.scale(1.0, 0.72)
        ctx.arc(0, 0, 9.5, 0, math.tau)
        ctx.set_source_rgba(0.14, 0.04, 0.05, 1.0)
        ctx.fill_preserve()
        _stroke_if_ink(ctx, ink_outline, 1.8)
        ctx.restore()
    elif mouth_state == "half":
        ctx.save()
        ctx.translate(18, my + 1)
        ctx.scale(1.0, 0.42)
        ctx.arc(0, 0, 7.5, 0, math.tau)
        ctx.set_source_rgba(0.18, 0.06, 0.07, 1.0)
        ctx.fill()
        ctx.restore()
    else:
        ctx.set_source_rgba(0.16, 0.07, 0.07, 0.92)
        ctx.set_line_width(2.6)
        ctx.move_to(10, my)
        ctx.line_to(26, my + (3 if emotion in ("scared", "sad") else 0))
        ctx.stroke()

    if sweat:
        dy = -26 + ((t * 18) % 20)
        ctx.set_source_rgba(0.78, 0.92, 1.0, 0.85)
        ctx.arc(-12, dy, 3.2, 0, math.tau)
        ctx.fill()
    if tears:
        ty = 2 + ((t * 24) % 28)
        ctx.set_source_rgba(0.75, 0.90, 1.0, 0.85)
        ctx.arc(4, ty, 2.8, 0, math.tau)
        ctx.fill()

    ctx.restore()  # end head

    # 4. Front arm (drawn over torso, holds props)
    _draw_two_segment_arm(ctx, -12 * build_w, -118, front_u, front_f, skin, outfit, ink_lw=ink_lw, prop=prop, t=t)

    ctx.restore()  # end upper body
    ctx.restore()  # end puppet


def generate_unique_cast(story_seed=None, roles=None):
    """
    Generate 100% unique Character DNA dicts for draw_full_body_puppet_34() so every story
    and every subscriber gets distinct faces, builds, hairstyles, beards, glasses, and outfits.
    roles: list of dicts like [{"name": "rakesh", "gender": "male", "age": "adult"}, ...]
    """
    import hashlib
    import random
    import time

    seed_str = str(story_seed) if story_seed else f"{time.time_ns()}-{os.getpid()}"
    seed_int = int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:12], 16)
    rng = random.Random(seed_int)

    skins = ["#D6A583", "#C6906B", "#B88262", "#A46E4E", "#8D5A3B", "#784A30"]
    male_hairs = ["short_male", "parted_male", "curly_male", "cap_worker", "turban"]
    elder_male_hairs = ["balding_elder", "parted_male", "turban"]
    female_hairs = ["long_loose", "bun", "braid", "bob_cut", "hooded_saree"]
    face_shapes = ["oval", "round", "square", "long", "sharp"]
    builds = ["slim", "average", "broad", "stout"]
    male_outfits = [
        ("#2A4668", "#D8C29D", "#1E242E", "collared_shirt"),
        ("#4A5D3F", "#C4B48C", "#23262B", "jacket"),
        ("#7A4A2E", "#E2C17A", "#2B2420", "kurta_placket"),
        ("#3B334D", "#C8A96A", "#1C1B24", "collared_shirt"),
        ("#6B2D35", "#D4A44C", "#242228", "kurta_placket"),
        ("#2E5259", "#B8D0D4", "#1B2328", "jacket"),
    ]
    female_outfits = [
        ("#7B2D36", "#D4A44C", "#5E1E26", "saree"),
        ("#1E5245", "#E0B65C", "#163D33", "saree"),
        ("#4E2A63", "#D8A657", "#361D45", "salwar_dupatta"),
        ("#9C4528", "#E6C47A", "#6E2E1A", "saree"),
        ("#284B63", "#D9B36C", "#1C3547", "salwar_dupatta"),
        ("#8B3A52", "#E2C08D", "#5E2436", "saree"),
    ]

    if not roles:
        roles = [
            {"name": "lead", "gender": "male", "age": "adult"},
            {"name": "elder", "gender": "male", "age": "elder"},
            {"name": "companion", "gender": "female", "age": "adult"},
        ]

    rng.shuffle(skins)
    rng.shuffle(face_shapes)
    rng.shuffle(builds)
    rng.shuffle(male_outfits)
    rng.shuffle(female_outfits)

    cast = {}
    for idx, r in enumerate(roles):
        name = r.get("name", f"char_{idx + 1}")
        gender = r.get("gender", "male")
        age = r.get("age", "adult")
        skin = skins[idx % len(skins)]
        face_shape = face_shapes[idx % len(face_shapes)]
        body_build = builds[idx % len(builds)]
        hair_color = "#6E6D72" if age == "elder" else rng.choice(["#141214", "#1E1816", "#261E1A"])

        if gender == "female":
            hs = "hooded_saree" if age == "elder" else female_hairs[idx % len(female_hairs)]
            o_main, o_acc, o_low, o_style = female_outfits[idx % len(female_outfits)]
            cast[name] = {
                "skin": skin,
                "hair": hair_color,
                "hair_style": hs,
                "outfit": o_main,
                "outfit_accent": o_acc,
                "lower_outfit": o_low,
                "outfit_style": o_style,
                "face_shape": face_shape,
                "body_build": body_build,
                "beard_style": "none",
                "mustache_style": "none",
                "glasses_style": rng.choice(["none", "round"]) if age == "elder" else "none",
                "bindi_color": rng.choice(["#C1121F", "#8B1E24", None]),
                "blink_offset": round(idx * 0.65, 2),
            }
        else:
            hs = elder_male_hairs[idx % len(elder_male_hairs)] if age == "elder" else male_hairs[idx % len(male_hairs)]
            o_main, o_acc, o_low, o_style = male_outfits[idx % len(male_outfits)]
            cast[name] = {
                "skin": skin,
                "hair": hair_color,
                "hair_style": hs,
                "outfit": o_main,
                "outfit_accent": o_acc,
                "lower_outfit": o_low,
                "outfit_style": o_style,
                "face_shape": face_shape,
                "body_build": body_build,
                "beard_style": rng.choice(["elder_beard", "none", "stubble"]) if age == "elder" else rng.choice(["none", "stubble", "full_beard", "goatee"]),
                "mustache_style": rng.choice(["thick", "handlebar", "thin"]) if age == "elder" else rng.choice(["none", "thin", "thick"]),
                "glasses_style": rng.choice(["round", "square", "half_rim"]) if age == "elder" else rng.choice(["none", "none", "square", "round"]),
                "bindi_color": None,
                "blink_offset": round(idx * 0.65, 2),
            }
    return cast
