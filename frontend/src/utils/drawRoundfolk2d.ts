export interface Roundfolk2dMember {
  id?: string;
  name?: string;
  outfit_style?: string;
  outfit_color?: string;
  accent_color?: string;
  hair_style?: string;
  hair_color?: string;
  hat?: string;
  accessories?: string[];
  scale?: number;
}

export interface DrawRoundfolk2dOpts {
  ctx: CanvasRenderingContext2D;
  cx: number;
  baseY: number; // ground foot contact Y
  scale?: number; // base pixel scale factor (1.0 = ~165px tall at standard preview, 0.45 for mini thumbnails)
  timeSec: number;
  action?: string;
  expression?: string;
  member?: Roundfolk2dMember;
  facing?: "left" | "right" | "camera";
  label?: string;
  showLabel?: boolean;
}

const VALID_HAIRS = new Set(["none", "short", "messy", "slick", "bun", "long", "curly", "bald"]);
const INK = "#11131B";

function resolveOutfitStyle(id: string, member?: Roundfolk2dMember): string {
  const s = String(member?.outfit_style || "").toLowerCase();
  if (s === "tshirt" || s === "shirt" || s === "coat" || s === "hoodie") return s;
  if (id === "boss") return "coat";
  if (id === "coworker" || id === "female") return "shirt";
  return "tshirt";
}

function resolveHairStyle(id: string, member?: Roundfolk2dMember): string {
  const h = String(member?.hair_style || "").toLowerCase();
  if (VALID_HAIRS.has(h)) return h;
  const hat = String(member?.hat || "").toLowerCase();
  if (VALID_HAIRS.has(hat)) return hat;
  if (id === "bunty") return "curly";
  if (id === "coworker" || id === "female") return "bun";
  if (id === "boss") return "none";
  return "short";
}

function resolveAccessories(id: string, member?: Roundfolk2dMember): Set<string> {
  if (Array.isArray(member?.accessories)) {
    return new Set(member.accessories.map((a) => String(a || "").toLowerCase().trim()).filter(Boolean));
  }
  const set = new Set<string>();
  if (id === "boss") set.add("tie");
  if (id === "viraj" || id === "narrator") set.add("glasses");
  const hat = String(member?.hat || "").toLowerCase().trim();
  if (hat && !VALID_HAIRS.has(hat) && hat !== "none") set.add(hat);
  return set;
}

/** Shared animated Canvas2D Roundfolk drawer used by ShotPreviewStage, AssetPreviewPicker, and CastEditorModal. */
export function drawRoundfolk2d(opts: DrawRoundfolk2dOpts): void {
  const { ctx, cx, baseY, timeSec, member, label } = opts;
  const id = String(member?.id || "bunty").toLowerCase();
  const memberScale = Number.isFinite(member?.scale) ? Number(member!.scale) : 1.0;
  const s = (opts.scale ?? 1.0) * memberScale;

  const action = String(opts.action || "idle").toLowerCase();
  const expr = String(opts.expression || "neutral").toLowerCase();
  const outfitColor = member?.outfit_color || (id === "boss" ? "#2B4C7E" : id === "coworker" ? "#2E8B57" : "#E05A36");
  const accentColor = member?.accent_color || (id === "boss" ? "#C83E3B" : "#F8FAFC");
  const hairColor = member?.hair_color || "#1C1917";
  const outfitStyle = resolveOutfitStyle(id, member);
  const hairStyle = resolveHairStyle(id, member);
  const acc = resolveAccessories(id, member);

  const isWalking = action === "walk" || action === "march" || action === "run";
  const isPanic = action === "panic" || expr === "panicked" || expr === "shocked";
  const isCelebrate = action === "celebrate" || expr === "happy";
  const speed = isPanic ? 12 : isWalking ? 6 : 3;
  const phase = timeSec * speed;
  const bob = isCelebrate
    ? -Math.abs(Math.sin(phase)) * 11 * s
    : isWalking
      ? -Math.abs(Math.sin(phase)) * 5 * s
      : Math.sin(timeSec * 2.4) * 1.8 * s;
  const walkSwing = isWalking ? Math.sin(phase) : 0;

  ctx.save();
  // Ground contact shadow
  ctx.fillStyle = "rgba(0,0,0,0.34)";
  ctx.beginPath();
  ctx.ellipse(cx, baseY, 34 * s, 9 * s, 0, 0, Math.PI * 2);
  ctx.fill();

  const torsoY = baseY - 56 * s + bob;
  const headY = torsoY - 46 * s;

  // Back hair layer (for long hair draping behind shoulders)
  if (hairStyle === "long") {
    ctx.fillStyle = hairColor;
    ctx.strokeStyle = INK;
    ctx.lineWidth = Math.max(1.5, 2.4 * s);
    ctx.beginPath();
    ctx.roundRect(cx - 28 * s, headY - 8 * s, 56 * s, 68 * s, 20 * s);
    ctx.fill();
    ctx.stroke();
  }

  // Legs + rounded shoes
  const drawLeg = (lx: number, swingOffset: number) => {
    ctx.strokeStyle = "#2A3142";
    ctx.lineWidth = Math.max(4, 11 * s);
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(cx + lx * s, baseY - 34 * s + bob * 0.4);
    ctx.lineTo(cx + (lx + swingOffset * 10) * s, baseY - 5 * s);
    ctx.stroke();

    ctx.fillStyle = INK;
    ctx.beginPath();
    ctx.ellipse(cx + (lx + swingOffset * 10 + 2) * s, baseY - 3 * s, 9 * s, 5 * s, 0, 0, Math.PI * 2);
    ctx.fill();
  };
  drawLeg(-9, walkSwing);
  drawLeg(9, -walkSwing);

  // Arms behind/beside torso
  ctx.strokeStyle = outfitColor;
  ctx.lineWidth = Math.max(4, 10 * s);
  ctx.lineCap = "round";
  ctx.beginPath();
  if (isCelebrate || isPanic) {
    ctx.moveTo(cx - 24 * s, torsoY - 10 * s);
    ctx.lineTo(cx - 42 * s, torsoY - 34 * s + Math.sin(phase) * 7 * s);
    ctx.moveTo(cx + 24 * s, torsoY - 10 * s);
    ctx.lineTo(cx + 42 * s, torsoY - 34 * s - Math.sin(phase) * 7 * s);
  } else if (action === "point") {
    ctx.moveTo(cx - 24 * s, torsoY - 10 * s);
    ctx.lineTo(cx - 32 * s, torsoY + 18 * s);
    ctx.moveTo(cx + 24 * s, torsoY - 10 * s);
    ctx.lineTo(cx + 52 * s, torsoY - 14 * s);
  } else {
    ctx.moveTo(cx - 24 * s, torsoY - 10 * s);
    ctx.lineTo(cx - 33 * s, torsoY + 18 * s + Math.sin(phase) * 8 * s);
    ctx.moveTo(cx + 24 * s, torsoY - 10 * s);
    ctx.lineTo(cx + 33 * s, torsoY + 18 * s - Math.sin(phase) * 8 * s);
  }
  ctx.stroke();

  // Torso body
  ctx.fillStyle = outfitColor;
  ctx.strokeStyle = INK;
  ctx.lineWidth = Math.max(1.5, 2.8 * s);
  ctx.beginPath();
  ctx.roundRect(cx - 26 * s, torsoY - 22 * s, 52 * s, 54 * s, 16 * s);
  ctx.fill();
  ctx.stroke();

  // Outfit Style Details
  if (outfitStyle === "coat") {
    // Inner white shirt V
    ctx.fillStyle = "#FFFFFF";
    ctx.beginPath();
    ctx.moveTo(cx - 11 * s, torsoY - 21 * s);
    ctx.lineTo(cx + 11 * s, torsoY - 21 * s);
    ctx.lineTo(cx, torsoY + 16 * s);
    ctx.closePath();
    ctx.fill();

    // Coat lapels
    ctx.fillStyle = outfitColor;
    ctx.strokeStyle = INK;
    ctx.lineWidth = Math.max(1, 1.8 * s);
    ctx.beginPath();
    ctx.moveTo(cx - 13 * s, torsoY - 21 * s);
    ctx.lineTo(cx - 2 * s, torsoY + 10 * s);
    ctx.lineTo(cx - 16 * s, torsoY + 8 * s);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(cx + 13 * s, torsoY - 21 * s);
    ctx.lineTo(cx + 2 * s, torsoY + 10 * s);
    ctx.lineTo(cx + 16 * s, torsoY + 8 * s);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else if (outfitStyle === "hoodie") {
    // Hood rim collar
    ctx.fillStyle = outfitColor;
    ctx.strokeStyle = INK;
    ctx.lineWidth = Math.max(1.2, 2.2 * s);
    ctx.beginPath();
    ctx.ellipse(cx, torsoY - 19 * s, 21 * s, 8 * s, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Drawstrings
    ctx.strokeStyle = accentColor;
    ctx.lineWidth = Math.max(1.2, 2.4 * s);
    ctx.beginPath();
    ctx.moveTo(cx - 6 * s, torsoY - 14 * s);
    ctx.lineTo(cx - 6 * s, torsoY + 4 * s);
    ctx.moveTo(cx + 6 * s, torsoY - 14 * s);
    ctx.lineTo(cx + 6 * s, torsoY + 4 * s);
    ctx.stroke();

    // Kangaroo pocket
    ctx.strokeStyle = "rgba(0,0,0,0.28)";
    ctx.lineWidth = Math.max(1, 1.8 * s);
    ctx.beginPath();
    ctx.roundRect(cx - 15 * s, torsoY + 10 * s, 30 * s, 14 * s, 5 * s);
    ctx.stroke();
  } else if (outfitStyle === "shirt") {
    // Crisp white collar + buttons
    ctx.fillStyle = "#FFFFFF";
    ctx.beginPath();
    ctx.moveTo(cx - 12 * s, torsoY - 21 * s);
    ctx.lineTo(cx, torsoY - 11 * s);
    ctx.lineTo(cx + 12 * s, torsoY - 21 * s);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = accentColor;
    for (const by of [-4, 8, 20]) {
      ctx.beginPath();
      ctx.arc(cx, torsoY + by * s, 2.2 * s, 0, Math.PI * 2);
      ctx.fill();
    }
  } else {
    // T-shirt crew ring
    ctx.strokeStyle = accentColor;
    ctx.lineWidth = Math.max(1.2, 2.4 * s);
    ctx.beginPath();
    ctx.arc(cx, torsoY - 21 * s, 10 * s, 0.15, Math.PI - 0.15);
    ctx.stroke();
  }

  // Tie
  if (acc.has("tie")) {
    ctx.fillStyle = accentColor;
    ctx.strokeStyle = INK;
    ctx.lineWidth = Math.max(1, 1.5 * s);
    ctx.beginPath();
    ctx.moveTo(cx - 4 * s, torsoY - 15 * s);
    ctx.lineTo(cx + 4 * s, torsoY - 15 * s);
    ctx.lineTo(cx + 5 * s, torsoY + 14 * s);
    ctx.lineTo(cx, torsoY + 21 * s);
    ctx.lineTo(cx - 5 * s, torsoY + 14 * s);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }

  // Lanyard + ID card
  if (acc.has("lanyard")) {
    ctx.strokeStyle = accentColor;
    ctx.lineWidth = Math.max(1.2, 2.2 * s);
    ctx.beginPath();
    ctx.moveTo(cx - 11 * s, torsoY - 21 * s);
    ctx.lineTo(cx + 3 * s, torsoY + 6 * s);
    ctx.lineTo(cx + 11 * s, torsoY - 21 * s);
    ctx.stroke();

    ctx.fillStyle = "#FFFFFF";
    ctx.strokeStyle = INK;
    ctx.lineWidth = Math.max(1, 1.5 * s);
    ctx.beginPath();
    ctx.roundRect(cx - 3 * s, torsoY + 5 * s, 12 * s, 15 * s, 2 * s);
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = accentColor;
    ctx.fillRect(cx - 1 * s, torsoY + 7 * s, 8 * s, 3 * s);
  }

  // White Sticker Head
  ctx.fillStyle = "#FFFDF7";
  ctx.strokeStyle = INK;
  ctx.lineWidth = Math.max(1.8, 3 * s);
  ctx.beginPath();
  ctx.ellipse(cx, headY, 27 * s, 28 * s, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Beard (lower jaw)
  if (acc.has("beard")) {
    ctx.fillStyle = hairColor;
    ctx.strokeStyle = INK;
    ctx.lineWidth = Math.max(1, 1.8 * s);
    ctx.beginPath();
    ctx.arc(cx, headY + 4 * s, 22 * s, 0.25, Math.PI - 0.25);
    ctx.quadraticCurveTo(cx, headY + 14 * s, cx + 21 * s, headY + 9 * s);
    ctx.fill();
    ctx.stroke();
  }

  // Eyes (blink every ~2.8s)
  const blink = Math.sin(timeSec * 2.2 + (id.charCodeAt(0) || 0)) > 0.96 ? 0.2 : 1;
  ctx.fillStyle = INK;
  const eyeOffsetX = opts.facing === "right" ? 3 * s : opts.facing === "left" ? -3 * s : 0;
  ctx.beginPath();
  ctx.ellipse(cx - 9 * s + eyeOffsetX, headY - 3 * s, 3.2 * s, 4.2 * blink * s, 0, 0, Math.PI * 2);
  ctx.ellipse(cx + 9 * s + eyeOffsetX, headY - 3 * s, 3.2 * s, 4.2 * blink * s, 0, 0, Math.PI * 2);
  ctx.fill();

  // Expressive Brows
  ctx.strokeStyle = INK;
  ctx.lineWidth = Math.max(1.2, 2.2 * s);
  ctx.lineCap = "round";
  ctx.beginPath();
  if (expr === "angry" || expr === "determined" || expr === "smug") {
    ctx.moveTo(cx - 14 * s + eyeOffsetX, headY - 12 * s);
    ctx.lineTo(cx - 5 * s + eyeOffsetX, headY - 9 * s);
    ctx.moveTo(cx + 14 * s + eyeOffsetX, headY - 12 * s);
    ctx.lineTo(cx + 5 * s + eyeOffsetX, headY - 9 * s);
  } else if (expr === "shocked" || expr === "worried" || expr === "panicked") {
    ctx.moveTo(cx - 14 * s + eyeOffsetX, headY - 11 * s);
    ctx.lineTo(cx - 5 * s + eyeOffsetX, headY - 14 * s);
    ctx.moveTo(cx + 14 * s + eyeOffsetX, headY - 11 * s);
    ctx.lineTo(cx + 5 * s + eyeOffsetX, headY - 14 * s);
  }
  ctx.stroke();

  // Animated Mouth
  ctx.fillStyle = INK;
  ctx.strokeStyle = INK;
  ctx.lineWidth = Math.max(1.2, 2 * s);
  const mouthY = headY + 11 * s;
  if (action === "talk" || action === "celebrate" || expr === "happy") {
    ctx.beginPath();
    ctx.arc(cx + eyeOffsetX, mouthY - 1 * s, (5.5 + Math.abs(Math.sin(timeSec * 8)) * 3) * s, 0, Math.PI);
    ctx.fill();
  } else if (isPanic || expr === "shocked") {
    ctx.beginPath();
    ctx.ellipse(cx + eyeOffsetX, mouthY + 2 * s, 4.5 * s, 6.2 * s, 0, 0, Math.PI * 2);
    ctx.fill();
  } else if (expr === "worried" || expr === "confused") {
    ctx.beginPath();
    ctx.arc(cx + eyeOffsetX, mouthY + 5 * s, 6 * s, Math.PI * 1.15, Math.PI * 1.85);
    ctx.stroke();
  } else {
    ctx.beginPath();
    ctx.moveTo(cx - 6 * s + eyeOffsetX, mouthY);
    ctx.quadraticCurveTo(cx + eyeOffsetX, mouthY + 3 * s, cx + 6 * s + eyeOffsetX, mouthY);
    ctx.stroke();
  }

  // Glasses / Sunglasses
  if (acc.has("glasses") || acc.has("sunglasses")) {
    const dark = acc.has("sunglasses");
    ctx.strokeStyle = INK;
    ctx.fillStyle = dark ? "#14161F" : "rgba(255,255,255,0.12)";
    ctx.lineWidth = Math.max(1.3, 2.3 * s);
    for (const gx of [-9, 9]) {
      ctx.beginPath();
      ctx.arc(cx + gx * s + eyeOffsetX, headY - 3 * s, 6.8 * s, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.moveTo(cx - 2.2 * s + eyeOffsetX, headY - 3 * s);
    ctx.lineTo(cx + 2.2 * s + eyeOffsetX, headY - 3 * s);
    ctx.stroke();
  }

  // Top Hair Styles
  ctx.fillStyle = hairColor;
  ctx.strokeStyle = INK;
  ctx.lineWidth = Math.max(1.4, 2.4 * s);
  if (hairStyle === "curly") {
    for (const [hx, hy, hr] of [
      [0, -28, 12],
      [-13, -24, 10],
      [13, -24, 10],
      [-21, -16, 8],
      [21, -16, 8],
    ]) {
      ctx.beginPath();
      ctx.arc(cx + hx * s, headY + hy * s, hr * s, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  } else if (hairStyle === "short" || hairStyle === "bun" || hairStyle === "long") {
    ctx.beginPath();
    ctx.ellipse(cx, headY - 21 * s, 25 * s, 11 * s, 0, Math.PI, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    if (hairStyle === "bun") {
      ctx.beginPath();
      ctx.arc(cx, headY - 33 * s, 9 * s, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  } else if (hairStyle === "slick") {
    ctx.beginPath();
    ctx.moveTo(cx - 24 * s, headY - 14 * s);
    ctx.quadraticCurveTo(cx - 10 * s, headY - 38 * s, cx + 25 * s, headY - 20 * s);
    ctx.quadraticCurveTo(cx + 6 * s, headY - 20 * s, cx - 24 * s, headY - 14 * s);
    ctx.fill();
    ctx.stroke();
  } else if (hairStyle === "messy") {
    ctx.beginPath();
    ctx.moveTo(cx - 25 * s, headY - 15 * s);
    ctx.lineTo(cx - 20 * s, headY - 34 * s);
    ctx.lineTo(cx - 9 * s, headY - 26 * s);
    ctx.lineTo(cx, headY - 38 * s);
    ctx.lineTo(cx + 10 * s, headY - 26 * s);
    ctx.lineTo(cx + 22 * s, headY - 33 * s);
    ctx.lineTo(cx + 25 * s, headY - 15 * s);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  } else if (hairStyle === "bald") {
    for (const side of [-1, 1]) {
      ctx.beginPath();
      ctx.ellipse(cx + side * 25 * s, headY - 5 * s, 4 * s, 7 * s, 0, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Cap (drawn above hair)
  if (acc.has("cap")) {
    ctx.fillStyle = accentColor;
    ctx.strokeStyle = INK;
    ctx.lineWidth = Math.max(1.4, 2.3 * s);
    ctx.beginPath();
    ctx.ellipse(cx, headY - 18 * s, 27 * s, 14 * s, 0, Math.PI, Math.PI * 2);
    ctx.fill();
    ctx.stroke();

    // Visor brim
    ctx.fillStyle = INK;
    ctx.beginPath();
    ctx.roundRect(cx - 6 * s, headY - 21 * s, 36 * s, 6 * s, 3 * s);
    ctx.fill();
  }

  // Headphones
  if (acc.has("headphones")) {
    ctx.strokeStyle = accentColor;
    ctx.lineWidth = Math.max(2, 4 * s);
    ctx.beginPath();
    ctx.arc(cx, headY - 2 * s, 29 * s, Math.PI + 0.15, -0.15);
    ctx.stroke();

    ctx.fillStyle = INK;
    ctx.strokeStyle = accentColor;
    ctx.lineWidth = Math.max(1.2, 2 * s);
    for (const side of [-1, 1]) {
      ctx.beginPath();
      ctx.roundRect(cx + (side * 28 - 4) * s, headY - 11 * s, 8 * s, 18 * s, 4 * s);
      ctx.fill();
      ctx.stroke();
    }
  }

  // Floating Name Pill Tag
  if (opts.showLabel && label) {
    const upper = label.toUpperCase();
    const fontSize = Math.max(9, Math.round(10 * s));
    ctx.font = `800 ${fontSize}px Poppins, Inter, sans-serif`;
    const padX = 8 * s;
    const textW = ctx.measureText(upper).width;
    const pillW = textW + padX * 2 + 10 * s;
    const pillH = Math.max(16, 19 * s);
    const pillX = cx - pillW / 2;
    const pillY = headY - (hairStyle === "bun" ? 56 : 49) * s;

    ctx.fillStyle = "rgba(12, 14, 20, 0.85)";
    ctx.strokeStyle = "rgba(255,255,255,0.22)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(pillX, pillY, pillW, pillH, pillH / 2);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = outfitColor;
    ctx.beginPath();
    ctx.arc(pillX + 9 * s, pillY + pillH / 2, 3 * s, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = "#FFFFFF";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(upper, pillX + 15 * s, pillY + pillH / 2 + 0.5);
  }

  ctx.restore();
}
