/**
 * Zero-asset Web Audio API synthesizer + Windows Desktop Notification helpers
 * for Leviathon Studio job completion alerts.
 */

const SOUND_MUTED_KEY = "leviathon.soundMuted";

let _audioCtx: AudioContext | null = null;
let _unlockBound = false;

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  if (_audioCtx && _audioCtx.state !== "closed") return _audioCtx;
  const Ctor =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!Ctor) return null;
  try {
    _audioCtx = new Ctor();
  } catch {
    _audioCtx = null;
  }
  return _audioCtx;
}

export function isSoundMuted(): boolean {
  try {
    return localStorage.getItem(SOUND_MUTED_KEY) === "true";
  } catch {
    return false;
  }
}

export function setSoundMuted(muted: boolean): void {
  try {
    localStorage.setItem(SOUND_MUTED_KEY, muted ? "true" : "false");
  } catch {
    /* ignore */
  }
}

/** Resume AudioContext on first user interaction anywhere in the UI so autoplay never blocks. */
export function initAudioUnlock(): () => void {
  if (typeof window === "undefined" || _unlockBound) return () => {};
  _unlockBound = true;
  const unlock = () => {
    const ctx = getAudioContext();
    if (ctx && ctx.state === "suspended") {
      void ctx.resume().catch(() => {});
    }
  };
  window.addEventListener("pointerdown", unlock, { passive: true, capture: true });
  window.addEventListener("keydown", unlock, { passive: true, capture: true });
  return () => {
    window.removeEventListener("pointerdown", unlock, { capture: true });
    window.removeEventListener("keydown", unlock, { capture: true });
    _unlockBound = false;
  };
}

/**
 * Play a crisp, bouncy synthesized "toing" chime (~0.35s) using Web Audio API:
 * warm triangle core (280Hz -> 620Hz with harmonic bounce) + subtle octave sine overtone.
 */
export function playToingSound(force = false): void {
  if (!force && isSoundMuted()) return;
  const ctx = getAudioContext();
  if (!ctx) return;

  const fire = () => {
    const now = ctx.currentTime;

    // Master limiter gain to keep peak well below clipping (0dBFS)
    const master = ctx.createGain();
    master.gain.setValueAtTime(0.85, now);
    master.connect(ctx.destination);

    // Core warm triangle "toing" with upward bend & elastic bounce
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(280, now);
    osc.frequency.exponentialRampToValueAtTime(620, now + 0.095);
    osc.frequency.exponentialRampToValueAtTime(535, now + 0.16);
    osc.frequency.exponentialRampToValueAtTime(645, now + 0.24);

    env.gain.setValueAtTime(0.0001, now);
    env.gain.exponentialRampToValueAtTime(0.24, now + 0.014);
    env.gain.exponentialRampToValueAtTime(0.11, now + 0.14);
    env.gain.exponentialRampToValueAtTime(0.0001, now + 0.36);

    osc.connect(env);
    env.connect(master);
    osc.start(now);
    osc.stop(now + 0.38);

    // Sparkle sine harmonic overtone
    const harm = ctx.createOscillator();
    const harmEnv = ctx.createGain();
    harm.type = "sine";
    harm.frequency.setValueAtTime(560, now);
    harm.frequency.exponentialRampToValueAtTime(980, now + 0.11);
    harm.frequency.exponentialRampToValueAtTime(1240, now + 0.23);

    harmEnv.gain.setValueAtTime(0.0001, now);
    harmEnv.gain.exponentialRampToValueAtTime(0.09, now + 0.018);
    harmEnv.gain.exponentialRampToValueAtTime(0.0001, now + 0.31);

    harm.connect(harmEnv);
    harmEnv.connect(master);
    harm.start(now);
    harm.stop(now + 0.33);
  };

  if (ctx.state === "suspended") {
    void ctx.resume().then(fire).catch(() => {});
  } else {
    fire();
  }
}

/** Play a gentle descending soft two-note chime when a job fails. */
export function playErrorSound(force = false): void {
  if (!force && isSoundMuted()) return;
  const ctx = getAudioContext();
  if (!ctx) return;

  const fire = () => {
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(360, now);
    osc.frequency.exponentialRampToValueAtTime(210, now + 0.24);

    env.gain.setValueAtTime(0.0001, now);
    env.gain.exponentialRampToValueAtTime(0.16, now + 0.015);
    env.gain.exponentialRampToValueAtTime(0.0001, now + 0.32);

    osc.connect(env);
    env.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + 0.34);
  };

  if (ctx.state === "suspended") {
    void ctx.resume().then(fire).catch(() => {});
  } else {
    fire();
  }
}

/** Request browser Notification permission cleanly when a job begins. */
export function requestDesktopNotificationPermission(): void {
  if (typeof window === "undefined" || !("Notification" in window)) return;
  if (Notification.permission === "default") {
    void Notification.requestPermission().catch(() => {});
  }
}

/** Show a native OS desktop notification when the browser tab is hidden/minimized. */
export function sendDesktopNotification(title: string, body: string, onClick?: () => void): void {
  if (typeof window === "undefined" || !("Notification" in window)) return;
  if (!document.hidden || Notification.permission !== "granted") return;
  try {
    const note = new Notification(title, {
      body,
      tag: `leviathon-${title.slice(0, 32)}`,
    });
    note.onclick = () => {
      window.focus();
      onClick?.();
      note.close();
    };
  } catch {
    /* ignore restricted Notification environments */
  }
}
