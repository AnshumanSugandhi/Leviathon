import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ChannelProvider } from "./context/ChannelContext";
import { StudioProvider } from "./context/StudioContext";
import { DashboardPage } from "./pages/DashboardPage";
import { InsightsPage } from "./pages/InsightsPage";
import { SeriesPage } from "./pages/SeriesPage";
import { StudioPage } from "./pages/StudioPage";
import { CastPage } from "./pages/CastPage";
import { PropsPage } from "./pages/PropsPage";
import { ClipperPage } from "./pages/ClipperPage";
import { FrameEditorPage } from "./pages/FrameEditorPage";
import { LibraryPage } from "./pages/LibraryPage";
import { UploadsPage } from "./pages/UploadsPage";
import { SkillsPage } from "./pages/SkillsPage";
import { ToolsPage } from "./pages/ToolsPage";
import { SettingsPage } from "./pages/SettingsPage";

export const App: React.FC = () => (
  <BrowserRouter>
    <ChannelProvider>
      <StudioProvider>
        <Layout>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/insights" element={<InsightsPage />} />
            <Route path="/studio" element={<StudioPage />} />
            <Route path="/series" element={<SeriesPage />} />
            <Route path="/cast" element={<CastPage />} />
            <Route path="/props" element={<PropsPage />} />
            <Route path="/clipper" element={<ClipperPage />} />
            <Route path="/editor" element={<FrameEditorPage />} />
            <Route path="/editor/:jobId" element={<FrameEditorPage />} />
            <Route path="/library" element={<LibraryPage />} />
            <Route path="/publish" element={<UploadsPage />} />
            <Route path="/uploads" element={<Navigate to="/publish" replace />} />
            <Route path="/skills" element={<SkillsPage />} />
            <Route path="/tools/watermark" element={<ToolsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      </StudioProvider>
    </ChannelProvider>
  </BrowserRouter>
);
