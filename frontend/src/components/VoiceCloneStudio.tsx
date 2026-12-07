import React, { useMemo, useRef, useState } from "react";
import { api, type VoiceItem, type WorkerStatus } from "../api/client";
import { Btn, Card, Dot, Empty, Field, Pill, Spinner, fmtTime } from "./ui";

interface Props {
  voices: VoiceItem[];
  worker: WorkerStatus;
  onChanged: () => void;
  notify: (msg: string, kind?: "ok" | "err") => void;
}

const EMOTIONS = ["neutral", "angry", "happy", "sad", "whisper", "shocked"];

export const VoiceCloneStudio: React.FC<Props> = ({ voices, worker, onChanged, notify }) => {
  const [name, setName] = useState("bunty");
  const [emotion, setEmotion] = useState("neutral");
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  const [auditionText, setAuditionText] = useState(
    "Sir, maine poori presentation theek kar di hai — dekhiye, ekdum perfect hai!",
  );
  const [auditionVoice, setAuditionVoice] = useState("auto");
  const [auditionEmotion, setAuditionEmotion] = useState("neutral");
  const [auditionEngine, setAuditionEngine] = useState("auto");
  const [auditionLang, setAuditionLang] = useState("hinglish");
  const [auditionBusy, setAuditionBusy] = useState(false);
  const [auditionUrl, setAuditionUrl] = useState("");
  const [auditionMeta, setAuditionMeta] = useState("");
  const [syncing, setSyncing] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const speakers = useMemo(
    () => Array.from(new Set(voices.map((v) => v.speaker))).sort(),
    [voices],
  );
  const syncedCount = voices.filter((v) => v.synced).length;

  const upload = async () => {
    if (!file) {
      notify("Choose a 6-10 second WAV or MP3 clip first.", "err");
      return;
    }
    setUploading(true);
    try {
      const res = await api.uploadVoice(file, name, emotion);
      const pushed = res.worker.connected;
      notify(
        pushed
          ? `Saved ${res.voice.name} and pushed it to the ${worker.kind || "GPU"} worker.`
          : `Saved ${res.voice.name} locally. Worker sync skipped: ${res.worker.error || "not connected"}`,
        pushed ? "ok" : "err",
      );
      setFile(null);
      onChanged();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setUploading(false);
    }
  };

  const audition = async () => {
    setAuditionBusy(true);
    try {
      const res = await api.audition({
        text: auditionText,
        speaker: auditionVoice === "auto" ? (speakers[0] || "narrator") : auditionVoice,
        emotion: auditionEmotion,
        lang: auditionLang,
        engine: auditionEngine,
      });
      if (auditionUrl) URL.revokeObjectURL(auditionUrl);
      setAuditionUrl(res.url);
      setAuditionMeta(res.engine || "unknown engine");
      notify(`Audition ready via ${res.engine || "TTS"}.`, "ok");
      setTimeout(() => audioRef.current?.play().catch(() => undefined), 120);
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setAuditionBusy(false);
    }
  };

  const syncAll = async () => {
    setSyncing(true);
    try {
      const res = await api.syncVoices();
      notify(`Pushed ${res.pushed}/${res.total} reference clips to the worker.`, res.ok ? "ok" : "err");
      onChanged();
    } catch (e) {
      notify(String(e), "err");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="grid-2">
      <div>
        <Card
          title="Clone a character voice"
          sub="Upload 6-10 seconds of clean speech. It is transcoded to 22.05 kHz mono WAV locally and mirrored to the GPU worker, where XTTS-v2 clones it."
        >
          <div className="grid-3">
            <Field label="Speaker name" hint="Becomes the cast id (bunty, boss…)">
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="bunty" />
            </Field>
            <Field label="Emotion tag" hint="Optional variant of the same speaker">
              <select value={emotion} onChange={(e) => setEmotion(e.target.value)}>
                {EMOTIONS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </Field>
            <Field label="Reference clip">
              <input
                type="file"
                accept=".wav,.mp3,.m4a,.ogg,.flac,.webm"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </Field>
          </div>

          <div className="row">
            <Btn variant="primary" onClick={upload} disabled={uploading}>
              {uploading ? <Spinner /> : "Save & sync voice"}
            </Btn>
            <Btn variant="ghost" onClick={syncAll} disabled={syncing || voices.length === 0}>
              {syncing ? <Spinner /> : `Re-sync all (${voices.length})`}
            </Btn>
            <span className={`pill ${worker.connected ? "ok" : "warn"}`}>
              <Dot state={worker.connected ? "ok" : "warn"} />
              {worker.connected
                ? `${worker.kind || "GPU"} · ${syncedCount}/${voices.length} synced`
                : "Worker offline — clips stay local"}
            </span>
          </div>
        </Card>

        <Card title={`Voice library · ${voices.length}`} sub="Filename encodes the speaker and emotion: bunty_angry.wav">
          {voices.length === 0 && <Empty>No cloned voices yet. Upload a clip above.</Empty>}
          {voices.map((v) => (
            <div key={v.name} className="row-between" style={{ padding: "9px 0", borderBottom: "1px solid var(--line)" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13 }}>{v.name}</div>
                <div className="tiny">
                  {v.speaker} · {v.emotion} · {fmtTime(v.duration)} · {v.size_kb} KB
                </div>
              </div>
              <div className="row">
                {v.synced ? <Pill tone="ok">synced</Pill> : <Pill tone="warn">local only</Pill>}
                <Btn
                  variant="danger"
                  sm
                  onClick={async () => {
                    try {
                      await api.deleteVoice(v.name);
                      notify(`Deleted ${v.name}.`, "ok");
                      onChanged();
                    } catch (e) {
                      notify(String(e), "err");
                    }
                  }}
                >
                  Delete
                </Btn>
              </div>
            </div>
          ))}
        </Card>
      </div>

      <div>
        <Card
          title="Audition a line"
          sub="Talks to the GPU worker's XTTS-v2 first; falls back to ElevenLabs then Edge-TTS if the worker is offline."
        >
          <Field label="Line to speak">
            <textarea rows={3} value={auditionText} onChange={(e) => setAuditionText(e.target.value)} />
          </Field>
          <div className="grid-3">
            <Field label="Voice">
              <select value={auditionVoice} onChange={(e) => setAuditionVoice(e.target.value)}>
                <option value="auto">{speakers[0] ? `Auto (${speakers[0]})` : "Auto (narrator)"}</option>
                {speakers.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </Field>
            <Field label="Emotion">
              <select value={auditionEmotion} onChange={(e) => setAuditionEmotion(e.target.value)}>
                {EMOTIONS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </Field>
            <Field label="Engine">
              <select value={auditionEngine} onChange={(e) => setAuditionEngine(e.target.value)}>
                <option value="auto">Auto</option>
                <option value="xtts_v2">XTTS-v2 (GPU clone)</option>
                <option value="indic_parler">Indic-Parler (GPU)</option>
                <option value="elevenlabs">ElevenLabs</option>
              </select>
            </Field>
          </div>
          <div className="row">
            <Btn variant="primary" onClick={audition} disabled={auditionBusy}>
              {auditionBusy ? <Spinner /> : "Speak this line"}
            </Btn>
            <select value={auditionLang} onChange={(e) => setAuditionLang(e.target.value)} style={{ maxWidth: 150 }}>
              <option value="hinglish">Hinglish</option>
              <option value="hi">Hindi</option>
              <option value="en">English</option>
            </select>
            {auditionMeta && <span className="pill accent">{auditionMeta}</span>}
          </div>
          {auditionUrl && (
            <audio ref={audioRef} src={auditionUrl} controls style={{ width: "100%", marginTop: 12 }} />
          )}
        </Card>

        <Card title="How cloning works here">
          <div className="kv">
            <span>1 · Upload</span>
            <span>FFmpeg → 22.05 kHz mono WAV in <code>data/voices/</code></span>
            <span>2 · Sync</span>
            <span>POSTed to <code>/voices/upload</code> on the Netflix-grade free worker</span>
            <span>3 · Cast</span>
            <span>The speaker name becomes a cast id the Director can use</span>
            <span>4 · Render</span>
            <span>Layer 2 calls <code>/tts</code> with that reference clip</span>
          </div>
          <p className="tiny" style={{ marginTop: 12 }}>
            Tip: 6-10s, one speaker, no music, no reverb. Emotion variants (<code>bunty_angry.wav</code>) are
            preferred over the neutral clip when the scene asks for that expression.
          </p>
        </Card>
      </div>
    </div>
  );
};
