/**
 * Gullak 2D multi-plane parallax stage.
 *
 * Every layer renders a self-contained procedural SVG plane (`proc:<plane>:<theme>`)
 * unless the asset is an http(s)/root-relative/data URL, in which case it falls
 * back to Remotion's <Img>. Depth drives both camera parallax and slow drift.
 *
 * Painted plates: when `shot.background_image` is set, a single illustrated
 * 2D plate (via <Img src={staticFile(...)} />) renders behind the cast inside
 * this camera/parallax container and every procedural SVG plane is skipped
 * (back planes and the foreground occluder, e.g. proc:foreground_frame:desk);
 * only the painted <Img> renders here, plus any external-asset layers. The
 * procedural SVG planes remain the fallback when it is omitted.
 */
import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { PARALLAX_DEPTHS, getLightTokens, getPalette, hexToRgba } from "./spec";
import type {
  CameraRigTransform,
  GullakLayer,
  GullakLightTokens,
  GullakPalette,
  GullakShot,
  GullakVariant,
} from "./types";

export interface ParallaxStageProps {
  layers: GullakLayer[];
  shot: GullakShot;
  variant: GullakVariant;
  frame: number;
  fps: number;
  width: number;
  height: number;
  camera: CameraRigTransform;
  /** When rendering a foreground-only split layer, skip the opaque backdrop fill. */
  transparent?: boolean;
}

function inferPlane(layer: GullakLayer): string {
  if (layer.plane) return String(layer.plane);
  const parts = String(layer.asset || "").split(":");
  if (parts[0] === "proc" && parts[1]) return parts[1];
  return layer.id || "mid_architecture";
}

function themeTag(asset: string): string {
  const parts = String(asset || "").split(":");
  return parts.length > 2 ? parts.slice(2).join(":") : "generic";
}

function matches(tag: string, keys: string[]): boolean {
  const lower = tag.toLowerCase();
  return keys.some((k) => lower.includes(k));
}

function isExternalAsset(asset: string): boolean {
  return /^(https?:|\/|data:|file:)/.test(String(asset || ""));
}

/** Resolve a per-shot background plate to an <Img> src (staticFile for local paths). */
export function resolveBackgroundImageSrc(image: string | undefined | null): string | null {
  const clean = String(image || "").trim();
  if (!clean) return null;
  if (/^(https?:)?\/\//i.test(clean) || /^(data|blob):/i.test(clean) || clean.startsWith("/")) return clean;
  return staticFile(clean.replace(/^public[\\/]/i, ""));
}

interface ScenePlaneProps {
  plane: string;
  tag: string;
  variant: GullakVariant;
  light: GullakLightTokens;
  palette: GullakPalette;
  width: number;
  height: number;
  frame: number;
  fps: number;
  uid: string;
}

/** Self-contained procedural SVG scene plane. Pure function of props → deterministic. */
const ScenePlane: React.FC<ScenePlaneProps> = ({
  plane,
  tag,
  variant,
  light,
  palette,
  width,
  height,
  frame,
  fps,
  uid,
}) => {
  const W = width;
  const H = height;
  const time = frame / Math.max(1, fps);
  const ink = palette.ink || "#15111C";
  const isHorror = variant === "deadlock_gullak_horror";
  // Law #8 QA root cause: "evening" (office_evening) was conflated with horror
  // night, forcing the dark-navy cracked-wall palette onto chupchaap_2d_film.
  // Only true night / the horror variant is dark; warm film targets stay warm.
  const isNight = isHorror || matches(tag, ["night"]);
  const isWarmFilm = !isHorror;
  const isMorning = matches(tag, ["morning"]);
  const isSunset = matches(tag, ["sunset", "golden"]);

  if (plane === "sky") {
    // Warm daytime office / golden twilight for the film variant, never navy horror.
    const top = isMorning ? "#8FC7E8" : isSunset ? "#E89B6B" : isWarmFilm ? "#F4C88E" : light.ambient;
    const mid = isMorning ? "#FFE7BE" : isSunset ? "#F2B33D" : isWarmFilm ? "#FFE2A8" : light.fog;
    const bottom = isMorning ? light.rim : isSunset ? "#FFD166" : isWarmFilm ? "#F08A3C" : hexToRgba(light.key, 0.85);
    const orbX = W * 0.74;
    const orbY = H * (isMorning ? 0.2 : 0.24);
    const orbR = Math.min(W, H) * (isHorror ? 0.04 : 0.055);
    const glowR = orbR * 5;
    const starCount = isNight ? 28 : 0;
    const clouds = [0.18, 0.62, 0.86];
    return (
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id={`${uid}-sky`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={top} />
            <stop offset="55%" stopColor={mid} />
            <stop offset="100%" stopColor={bottom} />
          </linearGradient>
          <radialGradient id={`${uid}-orb`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={hexToRgba(light.rim, 0.75)} />
            <stop offset="45%" stopColor={hexToRgba(light.key, 0.28)} />
            <stop offset="100%" stopColor={hexToRgba(light.key, 0)} />
          </radialGradient>
        </defs>
        <rect x="0" y="0" width={W} height={H} fill={`url(#${uid}-sky)`} />
        {Array.from({ length: starCount }).map((_, i) => {
          const sx = (i * 173 + 47) % W;
          const sy = ((i * 97 + 31) % Math.floor(H * 0.52)) + H * 0.02;
          const twinkle = 0.35 + 0.35 * Math.sin(time * 1.4 + i * 1.7);
          return <circle key={i} cx={sx} cy={sy} r={i % 5 === 0 ? 2.6 : 1.6} fill="#F4E4C1" opacity={twinkle} />;
        })}
        <circle cx={orbX} cy={orbY} r={glowR} fill={`url(#${uid}-orb)`} />
        <circle cx={orbX} cy={orbY} r={orbR} fill={isHorror ? "#DCE7F2" : light.rim} opacity={0.92} />
        {clouds.map((cy, i) => {
          const cx = ((time * (6 + i * 2) + i * W * 0.42) % (W + 520)) - 260;
          return (
            <g key={i} opacity={isHorror ? 0.2 : 0.32}>
              <ellipse cx={cx} cy={H * cy} rx={170 + i * 34} ry={30 + i * 8} fill={light.rim} />
              <ellipse cx={cx + 90} cy={H * cy + 12} rx={120} ry={24} fill={light.rim} />
            </g>
          );
        })}
      </svg>
    );
  }

  if (plane === "far_backdrop") {
    const baseColor = isNight ? "#1A2344" : isSunset ? "#C98A5E" : isWarmFilm ? "#B98A68" : light.ambient;
    const blocks = Array.from({ length: 11 }).map((_, i) => {
      const bw = W / 9.2;
      const x = i * bw * 0.92 - W * 0.04;
      const bh = H * (0.12 + ((i * 37) % 6) * 0.028);
      const y = H * 0.64 - bh;
      return { x, y, bw, bh, i };
    });
    return (
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id={`${uid}-far`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={hexToRgba(baseColor, 0.78)} />
            <stop offset="100%" stopColor={hexToRgba(light.shadow, 0.95)} />
          </linearGradient>
        </defs>
        {blocks.map((b) => (
          <g key={b.i}>
            <rect x={b.x} y={b.y} width={b.bw} height={b.bh + H * 0.16} fill={`url(#${uid}-far)`} rx={4} />
            {Array.from({ length: 6 }).map((_, wi) => {
              const wx = b.x + 14 + (wi % 3) * (b.bw * 0.27);
              const wy = b.y + 20 + Math.floor(wi / 3) * (b.bh * 0.34);
              const lit = (b.i * 7 + wi * 11) % 4 !== 0;
              return lit ? (
                <rect key={wi} x={wx} y={wy} width={b.bw * 0.12} height={Math.min(22, b.bh * 0.16)} fill={light.key} opacity={0.72} rx={2} />
              ) : null;
            })}
            {b.i % 3 === 0 && <rect x={b.x + b.bw * 0.28} y={b.y - 16} width={b.bw * 0.4} height={16} rx={2} fill={baseColor} />}
          </g>
        ))}
        {isHorror && (
          <g opacity={0.5}>
            <rect x={W * 0.3} y={H * 0.28} width={5} height={H * 0.12} fill={ink} />
            <rect x={W * 0.36} y={H * 0.31} width={5} height={H * 0.09} fill={ink} />
            <rect x={W * 0.78} y={H * 0.26} width={5} height={H * 0.14} fill={ink} />
          </g>
        )}
      </svg>
    );
  }

  if (plane === "set_floor") {
    const floorTop = H * 0.66;
    const vpX = W * 0.5;
    const vpY = H * 0.55;
    const floorA = isNight ? "#20264A" : isWarmFilm ? "#9A7A52" : "#6B5878";
    const floorB = isNight ? "#141A33" : isWarmFilm ? "#6E4F35" : "#4A3B57";
    return (
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id={`${uid}-floor`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={floorA} />
            <stop offset="100%" stopColor={floorB} />
          </linearGradient>
        </defs>
        <rect x="0" y={floorTop} width={W} height={H - floorTop} fill={`url(#${uid}-floor)`} />
        {Array.from({ length: 9 }).map((_, i) => {
          const fx = (i / 8) * W * 1.8 - W * 0.4;
          return (
            <line
              key={`v${i}`}
              x1={vpX + (fx - vpX) * 0.08}
              y1={floorTop}
              x2={fx}
              y2={H}
              stroke={hexToRgba(ink, 0.34)}
              strokeWidth={3}
            />
          );
        })}
        {Array.from({ length: 7 }).map((_, i) => {
          const p = (i + 0.6) / 7;
          const y = floorTop + Math.pow(p, 1.6) * (H - floorTop);
          return <line key={`h${i}`} x1="0" y1={y} x2={W} y2={y} stroke={hexToRgba(light.rim, isHorror ? 0.12 : 0.2)} strokeWidth={3} />;
        })}
        {Array.from({ length: 12 }).map((_, i) => {
          const px = (i * 211 + 59) % W;
          const py = floorTop + 40 + ((i * 137) % Math.max(1, Math.floor(H - floorTop - 90)));
          const rot = ((i * 47) % 70) - 35;
          return (
            <rect
              key={i}
              x={px}
              y={py}
              width={16 + (i % 4) * 8}
              height={7}
              rx={3}
              fill={i % 3 === 0 ? palette.accent : light.rim}
              opacity={0.22}
              transform={`rotate(${rot} ${px} ${py})`}
            />
          );
        })}
        <rect x="0" y={H * 0.9} width={W} height={H * 0.1} fill={hexToRgba(light.shadow, 0.55)} />
      </svg>
    );
  }

  if (plane === "foreground_frame") {
    const frameColor = hexToRgba(ink, 0.94);
    const isDesk = matches(tag, ["desk", "classroom", "bench"]);
    const isRailing = matches(tag, ["railing", "chawl", "balcony", "terrace"]);
    const isAwning = matches(tag, ["stall", "market", "shop", "chai"]);
    return (
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice">
        {isAwning ? (
          <>
            {Array.from({ length: 9 }).map((_, i) => {
              const aw = W / 9;
              const x = i * aw;
              return (
                <path
                  key={i}
                  d={`M ${x} 0 L ${x + aw} 0 L ${x + aw} ${H * 0.07} Q ${x + aw * 0.5} ${H * 0.115} ${x} ${H * 0.07} Z`}
                  fill={i % 2 === 0 ? hexToRgba(palette.accent, 0.9) : frameColor}
                  opacity={0.82}
                />
              );
            })}
          </>
        ) : (
          <>
            <path d={`M 0 0 L ${W * 0.085} 0 L ${W * 0.045} ${H} L 0 ${H} Z`} fill={frameColor} />
            <path d={`M ${W} 0 L ${W * 0.925} 0 L ${W * 0.965} ${H} L ${W} ${H} Z`} fill={frameColor} />
          </>
        )}
        {isDesk && (
          <>
            <rect x="0" y={H * 0.88} width={W * 0.42} height={H * 0.13} rx={14} fill={frameColor} />
            <rect x={W * 0.72} y={H * 0.89} width={W * 0.3} height={H * 0.12} rx={14} fill={frameColor} />
          </>
        )}
        {isRailing && (
          <g fill={frameColor}>
            <rect x={W * 0.55} y={H * 0.68} width={W * 0.45} height={H * 0.022} rx={8} />
            {Array.from({ length: 8 }).map((_, i) => (
              <rect key={i} x={W * 0.58 + i * W * 0.05} y={H * 0.68} width={W * 0.012} height={H * 0.32} rx={4} />
            ))}
          </g>
        )}
        {isHorror && (
          <>
            <path d={`M 0 ${H * 0.12} Q ${W * 0.5} ${H * 0.16} ${W} ${H * 0.1} L ${W} 0 L 0 0 Z`} fill={frameColor} opacity={0.35} />
            <g stroke={ink} strokeWidth={14} strokeLinecap="round" opacity={0.95}>
              <line x1={W * 0.5} y1={H * 0.05} x2={W * 0.5} y2={H * 0.14} />
              <line x1={W * 0.36} y1={H * 0.075} x2={W * 0.64} y2={H * 0.115} />
              <line x1={W * 0.36} y1={H * 0.115} x2={W * 0.64} y2={H * 0.075} />
            </g>
          </>
        )}
      </svg>
    );
  }

  // mid_architecture (default and main set plane)
  const isClassroom = matches(tag, ["classroom", "class", "bench", "school"]);
  const isChawl = matches(tag, ["chawl", "corridor", "gali", "mohalla"]);
  const isTerrace = matches(tag, ["terrace", "chhat"]);
  const isOffice = matches(tag, ["office", "meeting", "desk"]);
  const isMarket = matches(tag, ["market", "stall", "chai", "shop"]);
  const wallTop = H * 0.14;
  const wallBottom = H * 0.7;
  // Warm daytime office (peach/cream) for chupchaap_2d_film; navy only for horror night.
  const wallFill = isNight ? "#26305C" : isOffice ? (isSunset ? "#D9A066" : "#E3B07C") : isChawl ? "#C08552" : "#C98C58";
  const trim = hexToRgba(light.key, 0.9);

  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id={`${uid}-wall`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={wallFill} />
          <stop offset="100%" stopColor={isNight ? "#171E3A" : hexToRgba(wallFill, 0.72)} />
        </linearGradient>
        <linearGradient id={`${uid}-glow`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={light.key} stopOpacity={0.8} />
          <stop offset="100%" stopColor={light.key} stopOpacity={0} />
        </linearGradient>
      </defs>
      <rect x="0" y={wallTop} width={W} height={wallBottom - wallTop} fill={`url(#${uid}-wall)`} />
      <rect x="0" y={wallTop} width={W} height={12} fill={hexToRgba(ink, 0.5)} />

      {/* peeling plaster texture */}
      {Array.from({ length: 14 }).map((_, i) => {
        const px = (i * 157 + 41) % W;
        const py = wallTop + 30 + ((i * 113) % Math.max(1, Math.floor(wallBottom - wallTop - 80)));
        return (
          <rect
            key={`plaster-${i}`}
            x={px}
            y={py}
            width={40 + (i % 4) * 28}
            height={14 + (i % 3) * 10}
            rx={4}
            fill={hexToRgba(light.rim, 0.14)}
            transform={`rotate(${((i * 19) % 14) - 7} ${px} ${py})`}
          />
        );
      })}

      {isClassroom && (
        <>
          <rect x={W * 0.13} y={H * 0.22} width={W * 0.74} height={H * 0.28} rx={10} fill="#1F3B34" stroke={ink} strokeWidth={10} />
          {Array.from({ length: 4 }).map((_, i) => (
            <line
              key={`chalk-${i}`}
              x1={W * (0.2 + i * 0.06)}
              y1={H * (0.28 + i * 0.045)}
              x2={W * (0.44 + i * 0.08)}
              y2={H * (0.28 + i * 0.045)}
              stroke={hexToRgba("#EFE3C8", 0.55)}
              strokeWidth={8}
              strokeLinecap="round"
            />
          ))}
          <rect x={W * 0.55} y={H * 0.27} width={W * 0.2} height={H * 0.09} rx={6} fill={hexToRgba("#EFE3C8", 0.16)} />
          <rect x={W * 0.1} y={H * 0.19} width={W * 0.12} height={H * 0.22} rx={6} fill={isNight ? "#141B38" : "#3F6FA8"} stroke={ink} strokeWidth={8} />
          <rect x={W * 0.78} y={H * 0.19} width={W * 0.12} height={H * 0.22} rx={6} fill={isNight ? "#141B38" : "#3F6FA8"} stroke={ink} strokeWidth={8} />
          <rect x={W * 0.1} y={H * 0.19} width={W * 0.12} height={H * 0.05} rx={4} fill={hexToRgba(light.key, 0.65)} />
          <rect x={W * 0.78} y={H * 0.19} width={W * 0.12} height={H * 0.05} rx={4} fill={hexToRgba(light.key, 0.65)} />
          {Array.from({ length: 4 }).map((_, i) => {
            const bx = W * (0.08 + i * 0.24);
            return (
              <g key={`bench-${i}`}>
                <rect x={bx} y={H * 0.56} width={W * 0.18} height={H * 0.035} rx={8} fill="#7A4A34" stroke={ink} strokeWidth={6} />
                <rect x={bx + W * 0.015} y={H * 0.59} width={W * 0.14} height={H * 0.08} rx={4} fill="#1F2238" />
              </g>
            );
          })}
          <g stroke={ink} strokeWidth={10} opacity={0.92}>
            <line x1={W * 0.5} y1={H * 0.07} x2={W * 0.5} y2={H * 0.17} />
            <line x1={W * 0.3} y1={H * 0.11} x2={W * 0.7} y2={H * 0.11} strokeWidth={16} />
          </g>
        </>
      )}

      {isChawl && (
        <>
          {[0.08, 0.34, 0.6, 0.82].map((dx, i) => (
            <g key={i}>
              <rect x={W * dx} y={H * 0.24} width={W * 0.15} height={H * 0.34} rx={8} fill={i % 2 === 0 ? "#6B3E45" : "#2E6F68"} stroke={ink} strokeWidth={9} />
              <rect x={W * (dx + 0.015)} y={H * 0.27} width={W * 0.12} height={H * 0.12} rx={5} fill={hexToRgba(light.key, 0.55)} />
              <rect x={W * (dx + 0.015)} y={H * 0.43} width={W * 0.12} height={H * 0.13} rx={5} fill="#1A2138" stroke={ink} strokeWidth={6} />
            </g>
          ))}
          {[0.24, 0.5, 0.76].map((ly, i) => (
            <circle key={i} cx={W * ly} cy={H * 0.18} r={18} fill={light.rim} opacity={0.9} />
          ))}
          <rect x={W * 0.04} y={H * 0.57} width={W * 0.92} height={H * 0.025} fill={ink} opacity={0.8} />
        </>
      )}

      {isTerrace && (
        <>
          <rect x="0" y={H * 0.5} width={W} height={H * 0.21} fill={hexToRgba("#2A3158", 0.92)} />
          <rect x={W * 0.68} y={H * 0.28} width={W * 0.22} height={H * 0.24} rx={10} fill="#1D2748" stroke={ink} strokeWidth={10} />
          <rect x={W * 0.72} y={H * 0.24} width={W * 0.14} height={H * 0.05} rx={8} fill="#2E6F68" stroke={ink} strokeWidth={8} />
          <line x1={W * 0.05} y1={H * 0.34} x2={W * 0.58} y2={H * 0.37} stroke={ink} strokeWidth={6} />
          {[0.15, 0.3, 0.44].map((cx, i) => (
            <rect key={i} x={W * cx} y={H * 0.37} width={W * 0.07} height={H * 0.09} rx={6} fill={i % 2 === 0 ? palette.accent : palette.paper} opacity={0.85} />
          ))}
        </>
      )}

      {isOffice && (
        <>
          <rect x={W * 0.05} y={H * 0.26} width={W * 0.42} height={H * 0.32} rx={6} fill={isNight ? hexToRgba("#2B3566", 0.85) : isSunset ? "#F2B33D" : "#A9D6E5"} stroke={ink} strokeWidth={9} />
          <line x1={W * 0.26} y1={H * 0.26} x2={W * 0.26} y2={H * 0.58} stroke={ink} strokeWidth={7} />
          <rect x={W * 0.53} y={H * 0.25} width={W * 0.42} height={H * 0.22} rx={6} fill="#1F3B34" stroke={ink} strokeWidth={9} />
          {[0, 1, 2].map((i) => (
            <rect key={i} x={W * 0.57} y={H * (0.29 + i * 0.045)} width={W * (0.3 - i * 0.05)} height={8} rx={4} fill={hexToRgba("#FFD166", 0.6)} />
          ))}
          <rect x={W * 0.56} y={H * 0.53} width={W * 0.36} height={H * 0.13} rx={8} fill="#6B3E2E" stroke={ink} strokeWidth={9} />
          <rect x={W * 0.4} y={H * 0.16} width={W * 0.2} height={H * 0.02} rx={8} fill={light.rim} />
          <rect x={W * 0.58} y={H * 0.2} width={W * 0.28} height={H * 0.1} rx={8} fill={hexToRgba(light.key, 0.25)} />
        </>
      )}

      {isMarket && (
        <>
          {[0.06, 0.38, 0.7].map((sx, i) => (
            <g key={i}>
              <rect x={W * sx} y={H * 0.3} width={W * 0.24} height={H * 0.09} rx={6} fill={i === 1 ? "#B9472F" : i === 0 ? "#2C7A7B" : "#F2B33D"} stroke={ink} strokeWidth={8} />
              <rect x={W * sx} y={H * 0.39} width={W * 0.24} height={H * 0.05} rx={4} fill="#F4E4C1" opacity={0.85} />
              <rect x={W * sx} y={H * 0.44} width={W * 0.24} height={H * 0.2} rx={6} fill={hexToRgba(light.key, 0.22)} stroke={ink} strokeWidth={8} />
            </g>
          ))}
          <rect x={W * 0.08} y={H * 0.62} width={W * 0.8} height={H * 0.04} rx={8} fill="#7A4A34" stroke={ink} strokeWidth={8} />
          <circle cx={W * 0.22} cy={H * 0.2} r={24} fill={light.rim} />
        </>
      )}

      {!isClassroom && !isChawl && !isTerrace && !isOffice && !isMarket && (
        <>
          {[0.1, 0.38, 0.66].map((wx, i) => (
            <rect key={i} x={W * wx} y={H * 0.28} width={W * 0.18} height={H * 0.2} rx={6} fill={isNight ? "#141B38" : "#3F6FA8"} stroke={ink} strokeWidth={8} />
          ))}
        </>
      )}

      {/* Lamp pool / glow */}
      <ellipse cx={W * 0.5} cy={H * 0.18} rx={W * 0.34} ry={H * 0.22} fill={`url(#${uid}-glow)`} opacity={isHorror ? 0.32 : 0.22} />
      {isHorror && (
        <g stroke={hexToRgba(light.rim, 0.35)} strokeWidth={3} fill="none">
          <polyline points={`${W * 0.18},${H * 0.3} ${W * 0.22},${H * 0.36} ${W * 0.2},${H * 0.43} ${W * 0.25},${H * 0.5}`} />
          <polyline points={`${W * 0.75},${H * 0.32} ${W * 0.71},${H * 0.4} ${W * 0.74},${H * 0.47}`} />
        </g>
      )}
      {/* faint warm trim band at wall base */}
      <rect x="0" y={wallBottom - 10} width={W} height={14} fill={trim} opacity={0.18} />
    </svg>
  );
};

/** Multi-plane parallax stage. */
export const ParallaxStage: React.FC<ParallaxStageProps> = ({
  layers,
  shot,
  variant,
  frame,
  fps,
  width,
  height,
  camera,
  transparent = false,
}) => {
  const safeFps = Math.max(1, fps || 30);
  const timeSec = frame / safeFps;
  const palette = getPalette(variant);
  const light = getLightTokens(variant, shot.light);

  const sorted = [...(layers || [])].sort((a, b) => {
    const za = a.z ?? Math.round((PARALLAX_DEPTHS[inferPlane(a)] ?? 0.3) * 70);
    const zb = b.z ?? Math.round((PARALLAX_DEPTHS[inferPlane(b)] ?? 0.3) * 70);
    return za - zb;
  });

  // Depth offsets use the MOTION-only camera component so framing closeups
  // (uniform outer zoom) never tear the plate away from the cast.
  const motionScale = camera.parallaxScale ?? camera.scale;
  const motionTX = camera.parallaxTranslateXpct ?? camera.translateXpct;
  const motionTY = camera.parallaxTranslateYpct ?? camera.translateYpct;
  const depthZoomFor = (depth: number) => 1 + (motionScale - 1) * (0.12 + depth * 0.28);

  // Painted plate (back split only): replaces procedural back planes.
  const rawBackgroundImage = String(shot.background_image || shot.backgroundImage || "").trim();
  const hasPaintedPlate = Boolean(rawBackgroundImage);
  const backgroundSrc = transparent || !hasPaintedPlate ? null : resolveBackgroundImageSrc(rawBackgroundImage);
  // Painted plate active: skip every procedural SVG occluder over the plate
  // (proc:foreground_frame:desk and any proc:<plane> room/furniture box),
  // in both the back split and the front `transparent` split. Keep only
  // external-asset layers; lighting wash/grain/vignette live in Overlays.
  const isProceduralLayer = (layer: GullakLayer) =>
    String(layer.asset || "").startsWith("proc:") || !isExternalAsset(layer.asset);
  const visibleLayers = hasPaintedPlate ? sorted.filter((layer) => !isProceduralLayer(layer)) : sorted;
  const plateDepth = 0.16;
  const plateParallaxX = -motionTX * plateDepth * 1.25;
  const plateParallaxY = -motionTY * plateDepth * 1.25;

  // Stacking isolation: this root gets an explicit zIndex (back = 0, front
  // split = 60) so child layer z-indexes (0..70) can never escape and cover
  // the cast (Law #8: Boss/Bunty were painted under the opaque mid wall).
  return (
    <AbsoluteFill
      style={{
        overflow: "hidden",
        zIndex: transparent ? 60 : 0,
        backgroundColor: transparent ? "transparent" : variant === "deadlock_gullak_horror" ? palette.ink : "#E8B37A",
      }}
    >
      {backgroundSrc && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            width,
            height,
            zIndex: 1,
            transform: `translate(${plateParallaxX.toFixed(3)}%, ${plateParallaxY.toFixed(3)}%) scale(${(1.08 * depthZoomFor(plateDepth)).toFixed(4)})`,
            transformOrigin: "50% 46%",
            pointerEvents: "none",
          }}
        >
          <Img src={backgroundSrc} style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }} />
        </div>
      )}
      {!backgroundSrc &&
        visibleLayers.map((layer, index) => {
        const plane = inferPlane(layer);
        const depthRaw = layer.parallax_depth ?? PARALLAX_DEPTHS[plane] ?? 0.3;
        const depth = Math.max(0, Math.min(1, depthRaw));
        const z = layer.z ?? Math.round(depth * 70);
        const baseScale = layer.base_scale ?? 1 + depth * 0.16;
        const drift = layer.drift ?? layer.x_drift ?? 0;
        const driftX = drift * depth * Math.sin(timeSec * 0.35 + index * 0.9);
        const driftY = drift * depth * 0.25 * Math.cos(timeSec * 0.27 + index * 1.3);
        const parallaxX = -motionTX * depth * 1.25;
        const parallaxY = -motionTY * depth * 1.25;
        const depthZoom = depthZoomFor(depth);
        const tag = themeTag(layer.asset);
        const uid = `gullak-${layer.id || plane}-${index}`;

        const style: React.CSSProperties = {
          position: "absolute",
          inset: 0,
          width,
          height,
          zIndex: z,
          transform: `translate(${parallaxX.toFixed(3)}%, ${parallaxY.toFixed(3)}%) translate(${driftX.toFixed(2)}px, ${driftY.toFixed(2)}px) scale(${(baseScale * depthZoom).toFixed(4)})`,
          transformOrigin: "50% 46%",
          filter: layer.blur_px && layer.blur_px > 0 ? `blur(${layer.blur_px}px)` : undefined,
          pointerEvents: "none",
        };

        return (
          <div key={layer.id || `${plane}-${index}`} style={style}>
            {isExternalAsset(layer.asset) ? (
              <Img
                src={layer.asset}
                style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }}
              />
            ) : (
              <ScenePlane
                plane={plane}
                tag={tag}
                variant={variant}
                light={light}
                palette={palette}
                width={width}
                height={height}
                frame={frame}
                fps={safeFps}
                uid={uid}
              />
            )}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};
