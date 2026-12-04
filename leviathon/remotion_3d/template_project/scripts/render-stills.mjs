import { execFileSync } from "node:child_process";
import path from "node:path";

const [, , prefix = "out/shot_", framesArg = "30,90,150", scaleArg = "0.5", propsPath = ""] = process.argv;
const frames = framesArg
  .split(",")
  .map((f) => parseInt(f.trim(), 10))
  .filter((n) => Number.isFinite(n) && n >= 0);

for (const f of frames) {
  const outPng = `${prefix}${String(f).padStart(4, "0")}.png`;
  const args = ["remotion", "still", "src/index.ts", "Cartoon3DShort", outPng, "--frame", String(f), "--scale", scaleArg];
  if (propsPath) {
    args.push("--props", path.resolve(propsPath));
  }
  const npx = process.platform === "win32" ? "npx.cmd" : "npx";
  execFileSync(npx, args, { stdio: "inherit", shell: process.platform === "win32" });
}
