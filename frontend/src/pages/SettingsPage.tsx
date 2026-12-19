import React, { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  api,
  SOCIAL_STATUS_META,
  type ChannelBindingsMap,
  type ChannelId,
  type SettingsSnapshot,
  type SocialAccount,
  type SocialAppsSnapshot,
  type SocialPlatform,
  type WorkerStatus,
} from "../api/client";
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
  { id: "google_ai_studio", label: "Google AI Studio Key Pool Override" },
] as const;

const countPoolKeys = (value: string): number =>
  new Set((value || "").split(/[\s,]+/).map((p) => p.trim()).filter(Boolean)).size;

const normalizePoolValue = (value: string): string =>
  [...new Set((value || "").split(/[\s,]+/).map((p) => p.trim()).filter(Boolean))].join(",");

const CHANNEL_IDS: ChannelId[] = ["chupchaap", "deadlock", "clipper"];

export const SettingsPage: React.FC = () => {
  const { channelPresets, refreshChannels } = useChannel();
  const { theme, setTheme, showRemoteGpu, setShowRemoteGpu, notify } = useStudio();
  const [searchParams, setSearchParams] = useSearchParams();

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

  // Connected Social Accounts state
  const [socialApps, setSocialApps] = useState<SocialAppsSnapshot | null>(null);
  const [socialAccounts, setSocialAccounts] = useState<SocialAccount[]>([]);
  const [bindings, setBindings] = useState<ChannelBindingsMap | null>(null);
  const [publicBaseUrl, setPublicBaseUrl] = useState("");
  const [appInputs, setAppInputs] = useState<
    Record<SocialPlatform, { client_id: string; client_secret: string; config_id: string }>
  >({
    youtube: { client_id: "", client_secret: "", config_id: "" },
    instagram: { client_id: "", client_secret: "", config_id: "" },
  });
  const [connectChannel, setConnectChannel] = useState<Record<SocialPlatform, string>>({
    youtube: "chupchaap",
    instagram: "chupchaap",
  });
  const [socialBusy, setSocialBusy] = useState("");

  const refreshSocial = useCallback(async () => {
    try {
      const [appsRes, accsRes] = await Promise.all([api.publishApps(), api.listSocialAccounts()]);
      setSocialApps(appsRes);
      setPublicBaseUrl(appsRes.public_base_url || "");
      setSocialAccounts(accsRes.accounts || []);
      setBindings(accsRes.bindings);
    } catch {
      /* backend offline */
    }
  }, []);

  useEffect(() => {
    api.settings().then(setSettings).catch(() => undefined);
    refreshSocial();
  }, [refreshSocial]);

  // Surface OAuth redirect feedback when returning from Google / Instagram
  useEffect(() => {
    const connected = searchParams.get("connected");
    const name = searchParams.get("name");
    const err = searchParams.get("connect_error");
    if (connected) {
      notify(`Connected ${connected}${name ? ` (${name})` : ""}!`, "ok");
      refreshSocial();
      setSearchParams({}, { replace: true });
    } else if (err) {
      notify(err, "err");
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, setSearchParams, notify, refreshSocial]);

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
    const rawValue = keyInputs[provider] || "";
    const value = provider === "google_ai_studio" ? normalizePoolValue(rawValue) : rawValue.trim();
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
        const cleaned = prov === "google_ai_studio" ? normalizePoolValue(val) : val.trim();
        if (cleaned) apiKeysPayload[prov] = cleaned;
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
      notify(
        `Cleared ${provider} override for ${channelPresets[editChannel]?.label || editChannel} (using global key).`,
        "ok",
      );
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setChBusy(false);
    }
  };

  const saveSocialApp = async (platform: SocialPlatform) => {
    const form = appInputs[platform];
    setSocialBusy(`save:${platform}`);
    try {
      const res = await api.savePublishApp(platform, {
        client_id: form.client_id.trim() || undefined,
        client_secret: form.client_secret.trim() || undefined,
        config_id: platform === "instagram" ? form.config_id.trim() || undefined : undefined,
        public_base_url: publicBaseUrl.trim(),
      });
      setSocialApps(res);
      setAppInputs((prev) => ({
        ...prev,
        [platform]: { client_id: "", client_secret: "", config_id: "" },
      }));
      notify(`Saved ${platform} OAuth configuration.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSocialBusy("");
    }
  };

  const savePublicUrl = async () => {
    setSocialBusy("public_url");
    try {
      const res = await api.savePublishApp("instagram", { public_base_url: publicBaseUrl.trim() });
      setSocialApps(res);
      notify("Updated Public Base URL.", "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSocialBusy("");
    }
  };

  const startConnect = async (platform: SocialPlatform) => {
    setSocialBusy(`connect:${platform}`);
    try {
      const res = await api.connectSocial(platform, connectChannel[platform] || "");
      window.location.href = res.url;
    } catch (e) {
      notify(String(e), "err");
      setSocialBusy("");
    }
  };

  const toggleBinding = async (accountId: string, channelId: ChannelId, currentlyBound: boolean) => {
    setSocialBusy(`bind:${accountId}:${channelId}`);
    try {
      const res = await api.bindSocialAccount(accountId, channelId, !currentlyBound);
      setSocialAccounts(res.accounts);
      setBindings(res.bindings);
      notify(
        !currentlyBound
          ? `Bound ${res.account.name} to ${channelPresets[channelId]?.label || channelId}.`
          : `Unbound ${res.account.name} from ${channelPresets[channelId]?.label || channelId}.`,
        "ok",
      );
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSocialBusy("");
    }
  };

  const testAccount = async (acc: SocialAccount) => {
    setSocialBusy(`test:${acc.id}`);
    try {
      const res = await api.testSocialAccount(acc.id);
      if (res.ok) {
        const who = res.username ? `@${res.username}` : res.user_id ? `id ${res.user_id}` : "";
        notify(`Connection test OK${who ? ` (${who})` : ""}${res.note ? ` — ${res.note}` : ""}.`, "ok");
      } else {
        notify(res.error || "Connection test failed.", "err");
      }
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSocialBusy("");
    }
  };

  const disconnectAccount = async (acc: SocialAccount) => {
    setSocialBusy(`del:${acc.id}`);
    try {
      const res = await api.deleteSocialAccount(acc.id);
      setSocialAccounts(res.accounts);
      setBindings(res.bindings);
      notify(`Disconnected ${acc.name}.`, "ok");
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSocialBusy("");
    }
  };

  const copyText = async (val: string, label: string) => {
    try {
      await navigator.clipboard.writeText(val);
      notify(`Copied ${label} to clipboard.`, "ok");
    } catch {
      notify("Clipboard copy failed.", "err");
    }
  };

  const currentPreset = channelPresets[editChannel];

  return (
    <div>
      {/* Connected Accounts (YouTube & Instagram Auto-Upload) */}
      <Card
        className="hero"
        title="Connected Accounts · YouTube & Instagram Auto-Upload"
        sub="1-click OAuth connection ported from PeakCut. Configure your platform apps once (or via .env), connect accounts, and bind each account to a Leviathon channel."
        right={
          <div className="row" style={{ gap: 6 }}>
            <Pill tone={socialApps?.platforms.youtube.ready ? "ok" : "warn"}>
              YT {socialApps?.platforms.youtube.ready ? "App Ready" : "Setup Needed"}
            </Pill>
            <Pill tone={socialApps?.platforms.instagram.ready ? "ok" : "warn"}>
              IG {socialApps?.platforms.instagram.ready ? "App Ready" : "Setup Needed"}
            </Pill>
          </div>
        }
        style={{ marginBottom: 14 }}
      >
        <div className="grid-2" style={{ gap: 14, marginBottom: 14 }}>
          {(["youtube", "instagram"] as SocialPlatform[]).map((plat) => {
            const info = socialApps?.platforms[plat];
            const form = appInputs[plat];
            const isIg = plat === "instagram";
            return (
              <div
                key={plat}
                style={{
                  padding: 14,
                  borderRadius: 12,
                  border: "1px solid var(--line)",
                  background: "var(--bg)",
                }}
              >
                <div className="row-between" style={{ marginBottom: 8 }}>
                  <strong style={{ fontSize: 14 }}>
                    {plat === "youtube" ? "YouTube Shorts (Google OAuth)" : "Instagram Reels (Meta / IG Login)"}
                  </strong>
                  <Pill tone={info?.ready ? "ok" : "warn"}>
                    {info?.ready ? `Ready (${info.id_hint})` : "Not configured"}
                  </Pill>
                </div>

                <div className="tiny" style={{ marginBottom: 10, lineHeight: 1.5 }}>
                  {plat === "youtube"
                    ? "Google Cloud Console → APIs & Services → Credentials → OAuth 2.0 Client ID (Web application). Enable YouTube Data API v3."
                    : "Meta Developers → Add Instagram API with Instagram Login (or Facebook Login config ID). Requires Business or Creator IG account."}
                </div>

                {info?.redirect && (
                  <Field label="Copyable Redirect URI">
                    <div className="row" style={{ gap: 6 }}>
                      <input readOnly value={info.redirect} style={{ fontSize: 11.5 }} />
                      <Btn variant="ghost" sm onClick={() => copyText(info.redirect, `${plat} redirect URI`)}>
                        Copy
                      </Btn>
                    </div>
                  </Field>
                )}

                <div className="grid-2" style={{ gap: 8 }}>
                  <Field label={info?.id_label || "Client ID"}>
                    <input
                      value={form.client_id}
                      onChange={(e) =>
                        setAppInputs((p) => ({ ...p, [plat]: { ...p[plat], client_id: e.target.value } }))
                      }
                      placeholder={info?.id_hint ? `Saved: ${info.id_hint}` : "Paste ID"}
                    />
                  </Field>
                  <Field label={info?.secret_label || "Client Secret"}>
                    <input
                      type="password"
                      value={form.client_secret}
                      onChange={(e) =>
                        setAppInputs((p) => ({ ...p, [plat]: { ...p[plat], client_secret: e.target.value } }))
                      }
                      placeholder={info?.ready ? "•••••••• (leave blank to keep)" : "Paste secret"}
                    />
                  </Field>
                </div>

                {isIg && (
                  <Field label={info?.config_label || "Facebook Login Configuration ID (optional)"}>
                    <input
                      value={form.config_id}
                      onChange={(e) =>
                        setAppInputs((p) => ({ ...p, [plat]: { ...p[plat], config_id: e.target.value } }))
                      }
                      placeholder={info?.config_hint ? `Saved: ${info.config_hint}` : "Optional digits-only config_id"}
                    />
                  </Field>
                )}

                <div className="row-between" style={{ marginTop: 10, flexWrap: "wrap", gap: 8 }}>
                  <Btn
                    variant="ghost"
                    sm
                    onClick={() => saveSocialApp(plat)}
                    disabled={socialBusy === `save:${plat}`}
                  >
                    {socialBusy === `save:${plat}` ? <Spinner /> : "Save App"}
                  </Btn>

                  <div className="row" style={{ gap: 6 }}>
                    <select
                      aria-label={`Auto-bind channel for ${plat}`}
                      value={connectChannel[plat]}
                      onChange={(e) =>
                        setConnectChannel((p) => ({ ...p, [plat]: e.target.value }))
                      }
                      style={{ width: "auto", fontSize: 12 }}
                    >
                      <option value="">No auto-bind</option>
                      {CHANNEL_IDS.map((cid) => (
                        <option key={cid} value={cid}>
                          Bind: {channelPresets[cid]?.label || cid}
                        </option>
                      ))}
                    </select>
                    <Btn
                      variant="primary"
                      sm
                      onClick={() => startConnect(plat)}
                      disabled={!info?.ready || socialBusy === `connect:${plat}`}
                    >
                      {socialBusy === `connect:${plat}` ? <Spinner /> : `1-Click Connect ${plat === "youtube" ? "YouTube" : "Instagram"}`}
                    </Btn>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Public Base URL for Instagram Signed Links */}
        <div
          style={{
            padding: 12,
            borderRadius: 10,
            border: "1px solid var(--line)",
            background: "var(--bg)",
            marginBottom: 14,
          }}
        >
          <div className="row-between" style={{ gap: 12, flexWrap: "wrap" }}>
            <div style={{ flex: 1, minWidth: 260 }}>
              <label className="field" style={{ marginBottom: 4 }}>
                Public Base URL (for Instagram Reels signed MP4 links via ngrok / tunnel)
              </label>
              <div className="tiny">
                Active URL: <code>{socialApps?.effective_base_url || "http://localhost:8765"}</code>{" "}
                {socialApps?.https ? (
                  <Pill tone="ok">HTTPS signed links active</Pill>
                ) : (
                  <Pill tone="warn">Localhost (resumable upload fallback)</Pill>
                )}
              </div>
            </div>
            <div className="row" style={{ gap: 8, flex: 1, minWidth: 260 }}>
              <input
                value={publicBaseUrl}
                onChange={(e) => setPublicBaseUrl(e.target.value)}
                placeholder="https://xxxx.ngrok-free.app (leave blank for localhost)"
              />
              <Btn
                variant="ghost"
                sm
                onClick={savePublicUrl}
                disabled={socialBusy === "public_url"}
              >
                {socialBusy === "public_url" ? <Spinner /> : "Save URL"}
              </Btn>
            </div>
          </div>
        </div>

        {/* Connected Accounts & Per-Channel Bindings */}
        <div>
          <div className="row-between" style={{ marginBottom: 8 }}>
            <strong style={{ fontSize: 13 }}>Connected Accounts ({socialAccounts.length})</strong>
            {bindings && (
              <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                {CHANNEL_IDS.map((cid) => (
                  <span key={cid} className="tiny">
                    <strong>{channelPresets[cid]?.label || cid}:</strong>{" "}
                    YT {bindings[cid]?.youtube ? "✓" : "—"} · IG {bindings[cid]?.instagram ? "✓" : "—"}
                  </span>
                ))}
              </div>
            )}
          </div>

          {socialAccounts.length === 0 ? (
            <div className="tiny" style={{ padding: "10px 0" }}>
              No YouTube or Instagram accounts connected yet. Configure an app above and click <strong>1-Click Connect</strong>.
            </div>
          ) : (
            socialAccounts.map((acc) => (
              <div
                key={acc.id}
                className="row-between"
                style={{
                  padding: "10px 12px",
                  borderRadius: 10,
                  border: "1px solid var(--line)",
                  background: "var(--bg)",
                  marginBottom: 8,
                  flexWrap: "wrap",
                  gap: 10,
                }}
              >
                <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                  <Pill tone="accent">{acc.label}</Pill>
                  <strong>{acc.name}</strong>
                  {acc.status && SOCIAL_STATUS_META[acc.status] && (
                    <Pill tone={SOCIAL_STATUS_META[acc.status].tone}>{SOCIAL_STATUS_META[acc.status].label}</Pill>
                  )}
                  {(acc.detail || acc.status_note) && (
                    <span className="tiny">{acc.status_note || acc.detail}</span>
                  )}
                </div>

                <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                  <span className="tiny">Bind to:</span>
                  {CHANNEL_IDS.map((cid) => {
                    const isBound = (acc.channels || []).includes(cid);
                    return (
                      <button
                        key={cid}
                        type="button"
                        className={`chip ${isBound ? "active" : ""}`}
                        disabled={socialBusy === `bind:${acc.id}:${cid}`}
                        onClick={() => toggleBinding(acc.id, cid, isBound)}
                      >
                        {channelPresets[cid]?.label || cid} {isBound ? "✓" : ""}
                      </button>
                    );
                  })}
                  {acc.platform === "instagram" && (
                    <Btn
                      variant="ghost"
                      sm
                      onClick={() => testAccount(acc)}
                      disabled={socialBusy === `test:${acc.id}`}
                      title="Verify the stored token against Meta before queueing a Reel"
                    >
                      {socialBusy === `test:${acc.id}` ? <Spinner /> : "Test Connection"}
                    </Btn>
                  )}
                  <Btn
                    variant="danger"
                    sm
                    onClick={() => disconnectAccount(acc)}
                    disabled={socialBusy === `del:${acc.id}`}
                  >
                    Disconnect
                  </Btn>
                </div>
              </div>
            ))
          )}
        </div>
      </Card>

      <div className="grid-2">
        {/* Global API Keys */}
        <Card title="Global API Keys & Providers" sub="Fallback keys written to .env when a channel has no custom override.">
          {!settings && <div className="skeleton" style={{ height: 100 }} />}
          {settings && (
            <>
              {(settings.keys || []).map((k) => {
                const isGooglePool = k.provider === "google_ai_studio";
                const pastedCount = isGooglePool ? countPoolKeys(keyInputs[k.provider] || "") : 0;
                const poolCount = pastedCount > 0 ? pastedCount : (k.pool_count || 0);
                return (
                <div key={k.provider} style={{ marginBottom: 14 }}>
                  <div className="row-between" style={{ marginBottom: 6 }}>
                    <span style={{ fontSize: 12.5, fontWeight: 600 }}>{k.label}</span>
                    {isGooglePool && poolCount > 0 ? (
                      <Pill tone="ok">{poolCount} {poolCount === 1 ? "key" : "keys"} active in pool</Pill>
                    ) : k.configured ? <Pill tone="ok">configured</Pill> : <Pill tone="warn">missing</Pill>}
                  </div>
                  <div className="row">
                    {isGooglePool ? (
                      <textarea
                        rows={3}
                        placeholder={
                          k.configured
                            ? `•••••••• (${k.length} chars) — paste comma/newline-separated keys to replace pool`
                            : "Paste one key or comma/newline-separated Google AI Studio keys (GOOGLE_API_KEYS pool)"
                        }
                        value={keyInputs[k.provider] || ""}
                        onChange={(e) => setKeyInputs((prev) => ({ ...prev, [k.provider]: e.target.value }))}
                      />
                    ) : (
                      <input
                        type="password"
                        placeholder={k.configured ? `•••••••• (${k.length} chars)` : `Paste ${k.env_key}`}
                        value={keyInputs[k.provider] || ""}
                        onChange={(e) => setKeyInputs((prev) => ({ ...prev, [k.provider]: e.target.value }))}
                      />
                    )}
                    <Btn
                      variant="ghost"
                      sm
                      onClick={() => saveKey(k.provider)}
                      disabled={keyBusy === k.provider}
                    >
                      {keyBusy === k.provider ? <Spinner /> : "Save"}
                    </Btn>
                  </div>
                  {isGooglePool && (
                    <div className="tiny" style={{ marginTop: 4 }}>
                      Multiple keys are worked round-robin with 429 cooldown failover; leave an existing pool unchanged unless replacing it.
                    </div>
                  )}
                </div>
                );
              })}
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

        {/* Theme Switcher & Per-Channel Customization */}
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
              {CHANNEL_IDS.map((cid) => (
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
                const isGooglePool = prov.id === "google_ai_studio";
                const pastedCount = isGooglePool ? countPoolKeys(chApiKeys[prov.id] || "") : 0;
                return (
                  <div key={prov.id} style={{ marginBottom: 10 }}>
                    <div className="row-between" style={{ marginBottom: 4 }}>
                      <span className="tiny" style={{ fontWeight: 600 }}>{prov.label}</span>
                      {isGooglePool && pastedCount > 0 ? (
                        <Pill tone="ok">{pastedCount} {pastedCount === 1 ? "key" : "keys"} active in pool</Pill>
                      ) : status?.configured ? (
                        <Pill tone="ok">override ({status.length} chars)</Pill>
                      ) : (
                        <Pill>using global</Pill>
                      )}
                    </div>
                    <div className="row" style={{ gap: 6 }}>
                      {isGooglePool ? (
                        <textarea
                          rows={3}
                          value={chApiKeys[prov.id] || ""}
                          onChange={(e) => setChApiKeys((prev) => ({ ...prev, [prov.id]: e.target.value }))}
                          placeholder={
                            status?.configured
                              ? `•••••••• (${status.length} chars) — paste comma/newline-separated keys to replace pool`
                              : "Leave blank to inherit global pool, or paste comma/newline-separated keys"
                          }
                        />
                      ) : (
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
                      )}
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
            <div style={{ fontWeight: 650, fontSize: 13.5 }}>Show Remote Render Worker (Colab/Kaggle)</div>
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
