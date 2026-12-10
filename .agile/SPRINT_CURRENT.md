# SPRINT_CURRENT

## Tickets
- [x] #1 EpisodePlayer.tsx — shadow-mapSize 4096→1024(Draft)/2048(HD), dpr={1}, antialias:false + high-performance, replace SVG feTurbulence grain with static useMemo canvas URL.
  - Target: engines/remotion-3d/src/EpisodePlayer.tsx
  - DoD: Draft shadow-mapSize=1024, HD=2048, dpr={1}, antialias=false/high-performance, no feTurbulence grain SVG.
- [ ] #2 EffectComposer multisampling + lensblur gating — EpisodePlayer.tsx, ink.ts, lensblur.ts, actors.ts, roundfolk.ts
  - DoD: EffectComposer multisampling={0}, lensblur skipped in Draft / resolutionScale={0.5} in HD, CanvasTexture memoization verified.
- [ ] #3 sets.ts — guard missing laptop.glb & stack_of_files.glb before fetch
  - Target: engines/remotion-3d/src/sets.ts
  - DoD: GLB guards in place; tsc + npm run build pass; 5-frame Remotion render check passes.
- [ ] #4 Render API worker — backend/app/api/routes/worker.py
  - DoD: asyncio.Semaphore(2), RENDER_JOBS dict, /render/start (202), /render/status/{id}, /render/download/{id}; Ubuntu 24.04 GLVND packages + 10_nvidia.json.
- [ ] #5 GPU client + studio poll — backend GPU client + frontend/src/components/StudioWorkspace.tsx
  - DoD: Poll /render/status every 3s, forward live Rendered X/Y, concurrent jobs, strict_gpu; pytest + frontend build pass.
