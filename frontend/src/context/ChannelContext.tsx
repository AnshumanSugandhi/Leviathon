import React, { createContext, useContext, useEffect, useState } from "react";
import { api, type ActiveChannel, type ChannelId, type ChannelPresetsMap } from "../api/client";

export const ACTIVE_CHANNEL_STORAGE_KEY = "leviathon.activeChannel";

export const FALLBACK_CHANNEL_PRESETS: ChannelPresetsMap = {
  chupchaap: {
    label: "ChupChaap",
    engine: "roundfolk",
    default_set: "office_interior",
    default_font: "Poppins ExtraBold",
    default_voices: {
      "narrator/viraj": "P1bg08DkjqiVEzOn76yG",
      "kabir/viraj": "P1bg08DkjqiVEzOn76yG",
      bunty: "FZkK3TvQ0pjyDmT8fzIW",
      boss: "ypnkIsDASPgHZuanrF0q",
      "coworker/rohan": "OiDq2PXwmZTgNDudiUEo",
      female: "m8xuPUrPnV7Qel198nAA",
    },
  },
  deadlock: {
    label: "Deadlock.2D",
    engine: "deadlock_2d",
    default_set: "deserted_classroom",
    default_font: "Anton",
  },
  chitraverse: {
    label: "Chitraverse",
    engine: "deadlock_2d",
    default_set: "deserted_classroom",
    default_font: "Anton",
  },
  clipper: {
    label: "Viral Clips #3",
    engine: "clipper",
    default_layout: "facecam_top",
    default_font: "Poppins Black",
  },
};

export const CHANNEL_LIST: Array<{ id: ActiveChannel; label: string; color: string }> = [
  { id: "all", label: "All Channels", color: "var(--dim)" },
  { id: "chupchaap", label: "ChupChaap", color: "#FF8B33" },
  { id: "deadlock", label: "Deadlock.2D", color: "#818CF8" },
  { id: "chitraverse", label: "Chitraverse", color: "#38BDF8" },
  { id: "clipper", label: "Viral Clips #3", color: "#10B981" },
];

export function isChannelId(val: unknown): val is ChannelId {
  return val === "chupchaap" || val === "deadlock" || val === "chitraverse" || val === "clipper";
}

function readStoredChannel(): ActiveChannel {
  try {
    const saved = localStorage.getItem(ACTIVE_CHANNEL_STORAGE_KEY);
    if (saved === "all" || isChannelId(saved)) return saved;
  } catch {
    /* ignore storage errors */
  }
  return "all";
}

interface ChannelContextValue {
  activeChannel: ActiveChannel;
  setActiveChannel: (ch: ActiveChannel) => void;
  channelPresets: ChannelPresetsMap;
  refreshChannels: () => Promise<void>;
  loadingChannels: boolean;
  channelLabel: (id?: string) => string;
}

const ChannelContext = createContext<ChannelContextValue | null>(null);

export const ChannelProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [activeChannel, setActiveChannelState] = useState<ActiveChannel>(() => readStoredChannel());
  const [channelPresets, setChannelPresets] = useState<ChannelPresetsMap>(FALLBACK_CHANNEL_PRESETS);
  const [loadingChannels, setLoadingChannels] = useState(true);

  const refreshChannels = React.useCallback(async () => {
    try {
      const res = await api.listChannels();
      if (!res) return;
      setChannelPresets({
        chupchaap: res.chupchaap || FALLBACK_CHANNEL_PRESETS.chupchaap,
        deadlock: res.deadlock || FALLBACK_CHANNEL_PRESETS.deadlock,
        chitraverse: res.chitraverse || FALLBACK_CHANNEL_PRESETS.chitraverse,
        clipper: res.clipper || FALLBACK_CHANNEL_PRESETS.clipper,
      });
    } catch {
      /* use fallback presets when backend is offline */
    }
  }, []);

  useEffect(() => {
    let alive = true;
    refreshChannels().finally(() => {
      if (alive) setLoadingChannels(false);
    });
    return () => {
      alive = false;
    };
  }, [refreshChannels]);

  const setActiveChannel = (ch: ActiveChannel) => {
    setActiveChannelState(ch);
    try {
      localStorage.setItem(ACTIVE_CHANNEL_STORAGE_KEY, ch);
    } catch {
      /* ignore storage errors */
    }
  };

  const channelLabel = (id?: string) => {
    if (id === "all") return "All Channels";
    if (!id) return channelPresets.chupchaap?.label || FALLBACK_CHANNEL_PRESETS.chupchaap.label;
    if (isChannelId(id)) return channelPresets[id]?.label || FALLBACK_CHANNEL_PRESETS[id].label;
    return id;
  };

  return (
    <ChannelContext.Provider
      value={{
        activeChannel,
        setActiveChannel,
        channelPresets,
        refreshChannels,
        loadingChannels,
        channelLabel,
      }}
    >
      {children}
    </ChannelContext.Provider>
  );
};

export function useChannel(): ChannelContextValue {
  const ctx = useContext(ChannelContext);
  if (!ctx) {
    throw new Error("useChannel must be used within a ChannelProvider");
  }
  return ctx;
}
