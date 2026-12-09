const IST_OFFSET_MS = 330 * 60 * 1000;

/** Format a Date or epoch ms into "YYYY-MM-DDTHH:mm" in IST (Asia/Kolkata). */
export function toIstInputValue(msOrDate: number | Date): string {
  const ms = typeof msOrDate === "number" ? msOrDate : msOrDate.getTime();
  const ist = new Date(ms + IST_OFFSET_MS);
  const y = ist.getUTCFullYear();
  const m = String(ist.getUTCMonth() + 1).padStart(2, "0");
  const d = String(ist.getUTCDate()).padStart(2, "0");
  const hh = String(ist.getUTCHours()).padStart(2, "0");
  const mm = String(ist.getUTCMinutes()).padStart(2, "0");
  return `${y}-${m}-${d}T${hh}:${mm}`;
}

/** Convert an IST "YYYY-MM-DDTHH:mm" string into UTC RFC 3339 ("YYYY-MM-DDTHH:MM:00Z"). */
export function istInputToUtcIso(val: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(val.trim());
  if (!m) return val;
  const [, yy, mo, dd, hh, mm] = m;
  const utcMs = Date.UTC(Number(yy), Number(mo) - 1, Number(dd), Number(hh), Number(mm), 0) - IST_OFFSET_MS;
  return new Date(utcMs).toISOString().replace(/\.\d{3}Z$/, "Z");
}

/** Return the next "YYYY-MM-DDTHH:mm" (IST) for a given hour/minute; picks tomorrow if already passed (or if forceTomorrow=true). */
export function presetIstInput(hour: number, minute = 0, forceTomorrow = false): string {
  const nowUtc = Date.now();
  const istNow = new Date(nowUtc + IST_OFFSET_MS);
  const candidateUtc =
    Date.UTC(istNow.getUTCFullYear(), istNow.getUTCMonth(), istNow.getUTCDate(), hour, minute, 0) - IST_OFFSET_MS;
  const finalUtc = forceTomorrow || candidateUtc <= nowUtc + 60_000 ? candidateUtc + 86_400_000 : candidateUtc;
  return toIstInputValue(finalUtc);
}

export function formatIstDisplay(isoOrUnix: string | number | null | undefined): string {
  if (!isoOrUnix) return "—";
  const d = typeof isoOrUnix === "number" ? new Date(isoOrUnix * 1000) : new Date(isoOrUnix);
  if (Number.isNaN(d.getTime())) return String(isoOrUnix);
  try {
    return (
      d.toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "2-digit",
        month: "short",
        hour: "numeric",
        minute: "2-digit",
        hour12: true,
      }) + " IST"
    );
  } catch {
    return d.toISOString();
  }
}

export function formatCountdown(targetUnix: number | null | undefined, nowMs = Date.now()): string {
  if (!targetUnix) return "";
  const diffSec = Math.round(targetUnix - nowMs / 1000);
  if (diffSec <= 0) return "due now";
  const days = Math.floor(diffSec / 86400);
  const hrs = Math.floor((diffSec % 86400) / 3600);
  const mins = Math.floor((diffSec % 3600) / 60);
  if (days > 0) return `in ${days}d ${hrs}h`;
  if (hrs > 0) return `in ${hrs}h ${mins}m`;
  return `in ${Math.max(1, mins)}m`;
}
