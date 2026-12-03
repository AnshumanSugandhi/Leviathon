# Custom Voice Upload — Leviathon

Leviathon lets you upload your own audio file (mp3, wav, m4a, aac, ogg) to narrate every scene instead of using AI text-to-speech. This is useful when you want a specific voice, a recorded narration, or a cloned voice that no TTS provider offers.

## How It Works

1. You upload an audio file on **Layer 03 · Video Studio** (Custom Voice section)
2. The file is saved to your user folder under `voice-uploads/`
3. When you create the video, that same audio is copied to every scene's voiceover slot
4. Caption word-timing is estimated from each scene's voiceover text, so captions stay in sync
5. The custom voice path is stored in `draft.custom_voice` and sent to `/api/videos` as `custom_voice`

## Using the UI

1. Go to **Layer 03 · Video Studio**
2. Find the **Custom Voice (Optional)** card
3. Click **Choose File** and select an mp3/wav/m4a
4. Click **Upload Voice**
5. The filename appears as "Selected: ..." — this voice is now active
6. Click **Create Output Video →**

To remove it, click **Clear Custom Voice** — the job falls back to the Layer 2 TTS voice.

## API

### POST /api/voices/upload

**FormData:** `file` (audio file)

**Response:**
```json
{
  "ok": true,
  "path": "C:\\peakcut\\data\\users\\u_local\\voice-uploads\\myvoice.mp3",
  "name": "myvoice.mp3"
}
```

Pass the returned `path` as `custom_voice` in the `/api/videos` request body.

### Behavior in the Pipeline

In `leviathon/layers/voice.py`, `synthesize()` accepts a `custom_voice` parameter:

- If `custom_voice` points to an existing file → that file is copied to `assets/voice-00.mp3`, `voice-01.mp3`, etc. for every scene
- Caption words are estimated from the scene's `voiceover` text (evenly spaced across the scene duration)
- If no custom voice is set → normal TTS synthesis runs (Edge, Gemini, ElevenLabs, etc.)

## Notes

- The uploaded file is stored per-user. It persists across page reloads as long as the server keeps running (it is saved to disk, not just memory).
- The custom voice is used for **all scenes** in the video. You cannot have different custom voices per scene in the current version.
- If the audio is shorter than the total script duration, the last scene may be padded with silence; if longer, it is used as-is (FFmpeg `-shortest` during assembly).
- For best caption sync, keep your scene voiceover text length roughly proportional to the audio duration.
