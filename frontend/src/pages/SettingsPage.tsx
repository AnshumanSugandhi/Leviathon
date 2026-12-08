import React, { useCallback, useEffect, useState } from "react";
import { api, type ChannelId, type SettingsSnapshot, type WorkerStatus } from "../api/client";
import { FONT_FAMILIES } from "../captionPresets";
import { GpuSettings } from "../components/GpuSettings";
import { Btn, Card, Field, Pill, Spinner } from "../components/ui";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";
import { THEMES } from "../theme";

const CHANNEL_PROVIDERS = [
  { id: "elevenlabs", label: "ElevenLabs API Key Override" },
  { id: "groq", label: "Groq API Key Override" },
  { id: "gemini", label: "Google Gemini Key Override" },
  { id: "openrouter", label: "OpenRouter Key Override" },
] as const;

export const SettingsPage: React.FC = () => {
  const { channelPresets, refreshChannels } = useChannel();
  const { theme, setTheme, showRemoteGpu, setShowRemoteGpu, notify } = useStudio();

  const [settings, setSettings] = useState<SettingsSnapshot | null>(null);
  const [keyInputs, setKeyInputs] = useState<Record<string, string>>({});
  const [keyBusy, setKeyBusy] = useState("");
  const [worker, setWorker] = useState<WorkerStatus>({ connected: false });

  // Per-channel customization state
  const [editChannel, setEditChannel] = useState<ChannelId>("chupchaap");
  const [chLabel, setChLabel] = useState("");
  const [chDefaultSet, setChDefaultSet] = useState("");
  const [chDefaultLayout, setChDefaultLayout] = useState("");
  const [chDefaultFont, setChDefaultFont] = useState("Poppins ExtraBold");
  const [chVoices, setChVoices] = useState<Record<string, string>>({});
  const [chApiKeys, setChApiKeys] = useState<Record<string, string>>({});
  const [chBusy, setChBusy] = useState(false);

  useEffect(() => {
    api.settings().then(setSettings).catch(() => undefined);
  }, []);

  useEffect(() => {
    const preset = channelPresets[editChannel];
    if (!preset) return;
    setChLabel(preset.label || "");
    setChDefaultSet(preset.default_set || "");
    setChDefaultLayout(preset.default_layout || "");
    setChDefaultFont(preset.default_font || "Poppins ExtraBold");
    setChVoices({ ...(preset.default_voices || {}) });
    setChApiKeys({});
  }, [editChannel, channelPresets]);

  const refreshWorker = useCallback(async () => {
    try {
      const res = await api.workerStatus();
      setWorker(res);
    } catch {
      setWorker({ connected: false, reason: "Backend unreachable." });
    }
  }, []);

  useEffect(() => {
    if (showRemoteGpu) {
      refreshWorker();
    }
  }, [showRemoteGpu, refreshWorker]);

  const saveKey = async (provider: string) => {
    const value = (keyInputs[provider] || "").trim();
    if (!value) {
      notify("Paste a key first.", "err");
      return;
    }
    setKeyBusy(provider);
    try {
      const res = await api.saveKey(provider, value);
      setKeyInputs((prev) => ({ ...prev, [provider]: "" }));
      notify(
        res.persisted ? `${provider} key saved to .env` : `${provider} key active for this session only`,
        "ok",
      );
      setSettings(await api.settings());
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setKeyBusy("");
    }
  };

  const saveChannelCustomization = async () => {
    setChBusy(true);
    try {
      const apiKeysPayload: Record<string, string> = {};
      for (const [prov, val] of Object.entries(chApiKeys)) {
        if (val.trim()) apiKeysPayload[prov] = val.trim();
      }
      await api.updateChannel(editChannel, {
        label: chLabel.trim() || undefined,
        default_set: chDefaultSet.trim() || undefined,
        default_layout: chDefaultLayout.trim() || undefined,
        default_font: chDefaultFont,
        default_voices: Object.keys(chVoices).length > 0 ? chVoices : undefined,
        api_keys: Object.keys(apiKeysPayload).length > 0 ? apiKeysPayload : undefined,
      });
      setChApiKeys({});
      await refreshChannels();
      notify(`Saved ${chLabel || editChannel} channel presets & API configuration.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setChBusy(false);
    }
  };

  const clearChannelApiKey = async (provider: string) => {
    setChBusy(true);
    try {
      await api.updateChannel(editChannel, { api_keys: { [provider]: "" } });
      await refreshChannels();
      notify(`Cleared ${provider} override for ${channelPresets[editChannel]?.label || editChannel} (using global key).`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setChBusy(false);
    }
  };

  const currentPreset = channelPresets[editChannel];

  return (
    <div>
      <div className="grid-2">
        {/* Global API Keys */}
        <Card title="Global API Keys & Providers" sub="Fallback keys written to .env when a channel has no custom override.">
          {!settings && <div className="skeleton" style={{ height: 100 }} />}
          {settings && (
            <>
              {(settings.keys || []).map((k) => (
                <div key={k.provider} style={{ marginBottom: 14 }}>
                  <div className="row-between" style={{ marginBottom: 6 }}>
                    <span style={{ fontSize: 12.5, fontWeight: 600 }}>{k.label}</span>
                    {k.configured ? <Pill tone="ok">configured</Pill> : <Pill tone="warn">missing</Pill>}
                  </div>
                  <div className="row">
                    <input
                      type="password"
                      placeholder={k.configured ? `•••••••• (${k.length} chars)` : `Paste ${k.env_key}`}
                      value={keyInputs[k.provider] || ""}
                      onChange={(e) => setKeyInputs((prev) => ({ ...prev, [k.provider]: e.target.value }))}
                    />
                    <Btn
                      variant="ghost"
                      sm
                      onClick={() => saveKey(k.provider)}
                      disabled={keyBusy === k.provider}
                    >
                      {keyBusy === k.provider ? <Spinner /> : "Save"}
                    </Btn>
                  </div>
                </div>
              ))}
              <div className="kv" style={{ marginTop: 10 }}>
                <span>Story model</span>
                <span>{settings.models.story}</span>
                <span>Director model</span>
                <span>{settings.models.director}</span>
                <span>SEO model</span>
                <span>{settings.models.seo}</span>
                <span>Draft / HD scale</span>
                <span>{settings.quality.draft_scale}× / {settings.quality.hd_scale}×</span>
              </div>
            </>
          )}
        </Card>

        {/* Theme Switcher */}
        <div>
          <Card title="Studio Theme" sub="Pick one of the 5 built-in Leviathon Studio palettes.">
            <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
              {THEMES.map((t) => {
                const active = theme === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    className={`chip ${active ? "active" : ""}`}
                    onClick={() => setTheme(t.id)}
                    style={{ display: "inline-flex", alignItems: "center", gap: 8 }}
                  >
                    <span
                      style={{
                        width: 11,
                        height: 11,
                        borderRadius: "50%",
                        background: t.swatch,
                        border: "1px solid rgba(0,0,0,0.2)",
                      }}
                    />
                    <span>{t.name}</span>
                  </button>
                );
              })}
            </div>
          </Card>

          {/* Per-Channel API & Preset Customization */}
          <Card
            title="Channel API & Preset Customization"
            sub="Customize each channel's defaults, ElevenLabs voice IDs, and optional per-channel API key overrides."
            right={<Pill tone="accent">{currentPreset?.engine}</Pill>}
          >
            <div className="row" style={{ flexWrap: "wrap", gap: 8, marginBottom: 14 }}>
              {(["chupchaap", "deadlock", "clipper"] as ChannelId[]).map((cid) => (
                <button
                  key={cid}
                  type="button"
                  className={`chip ${editChannel === cid ? "active" : ""}`}
                  onClick={() => setEditChannel(cid)}
                >
                  {channelPresets[cid]?.label || cid}
                </button>
              ))}
            </div>

            <div className="grid-2" style={{ gap: 12 }}>
              <Field label="Channel Display Name">
                <input value={chLabel} onChange={(e) => setChLabel(e.target.value)} />
              </Field>
              <Field label="Default Caption Font">
                <select value={chDefaultFont} onChange={(e) => setChDefaultFont(e.target.value)}>
                  {FONT_FAMILIES.map((f) => (
                    <option key={f} value={f}>
                      {f}
                    </option>
                  ))}
                </select>
              </Field>
            </div>

            {currentPreset?.default_set !== undefined && (
              <Field label="Default Scene / Set">
                <input
                  value={chDefaultSet}
                  onChange={(e) => setChDefaultSet(e.target.value)}
                  placeholder="office_interior"
                />
              </Field>
            )}

            {currentPreset?.default_layout !== undefined && (
              <Field label="Default Clipper Layout">
                <select value={chDefaultLayout} onChange={(e) => setChDefaultLayout(e.target.value)}>
                  <option value="facecam_top">facecam_top</option>
                  <option value="split_50_50">split_50_50</option>
                  <option value="center_crop">center_crop</option>
                  <option value="podcast_two_cam">podcast_two_cam</option>
                </select>
              </Field>
            )}

            {Object.keys(chVoices).length > 0 && (
              <div style={{ marginTop: 10, marginBottom: 12 }}>
                <label className="field">Channel ElevenLabs Voice IDs</label>
                <div className="grid-2" style={{ gap: 10 }}>
                  {Object.entries(chVoices).map(([role, vid]) => (
                    <Field key={role} label={role}>
                      <input
                        value={vid}
                        onChange={(e) => setChVoices((prev) => ({ ...prev, [role]: e.target.value }))}
                        placeholder="ElevenLabs Voice ID"
                      />
                    </Field>
                  ))}
                </div>
              </div>
            )}

            <div style={{ marginTop: 10, paddingTop: 12, borderTop: "1px solid var(--line)" }}>
              <label className="field">Per-Channel API Key Overrides (optional)</label>
              {CHANNEL_PROVIDERS.map((prov) => {
                const status = currentPreset?.api_keys?.[prov.id];
                return (
                  <div key={prov.id} style={{ marginBottom: 10 }}>
                    <div className="row-between" style={{ marginBottom: 4 }}>
                      <span className="tiny" style={{ fontWeight: 600 }}>{prov.label}</span>
                      {status?.configured ? (
                        <Pill tone="ok">override ({status.length} chars)</Pill>
                      ) : (
                        <Pill>using global</Pill>
                      )}
                    </div>
                    <div className="row" style={{ gap: 6 }}>
                      <input
                        type="password"
                        value={chApiKeys[prov.id] || ""}
                        onChange={(e) => setChApiKeys((prev) => ({ ...prev, [prov.id]: e.target.value }))}
                        placeholder={
                          status?.configured
                            ? `•••••••• (${status.length} chars) — enter new key to replace`
                            : "Leave blank to inherit global key"
                        }
                      />
                      {status?.configured && (
                        <Btn
                          variant="ghost"
                          sm
                          onClick={() => clearChannelApiKey(prov.id)}
                          disabled={chBusy}
                        >
                          Clear
                        </Btn>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="row" style={{ marginTop: 12, justifyContent: "flex-end" }}>
              <Btn variant="primary" onClick={saveChannelCustomization} disabled={chBusy}>
                {chBusy ? <Spinner /> : `Save ${currentPreset?.label || editChannel} Settings`}
              </Btn>
            </div>
          </Card>
        </div>
      </div>

      {/* Advanced Section */}
      <Card
        title="Advanced"
        sub="Optional power-user settings hidden from the default studio workflow."
        style={{ marginTop: 14 }}
      >
        <div className="switch-row">
          <div>
            <div style={{ fontWeight: 650, fontSize: 13.5 }}>Show Remote GPU Worker (Colab/Kaggle)</div>
            <div className="tiny">
              Reveal the external Colab / Kaggle tunnel configuration panel and worker render target option.
            </div>
          </div>
          <label className="row" style={{ gap: 8, cursor: "pointer", flexShrink: 0 }}>
            <input
              type="checkbox"
              style={{ width: "auto" }}
              checked={showRemoteGpu}
              onChange={(e) => setShowRemoteGpu(e.target.checked)}
            />
            <span className="tiny" style={{ fontWeight: 600 }}>
              {showRemoteGpu ? "Enabled" : "Hidden"}
            </span>
          </label>
        </div>

        {showRemoteGpu && (
          <div style={{ marginTop: 16 }}>
            <GpuSettings worker={worker} onChanged={refreshWorker} notify={notify} showApiKeys={false} />
          </div>
        )}
      </Card>
    </div>
  );
};
