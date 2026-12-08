import React, { useEffect } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { FrameEditor } from "../components/FrameEditor";
import { Btn, Card, Empty } from "../components/ui";
import { useStudio } from "../context/StudioContext";

export const FrameEditorPage: React.FC = () => {
  const { jobId } = useParams<{ jobId?: string }>();
  const navigate = useNavigate();
  const { jobs, activeJobId, setActiveJobId, refreshJobs, notify } = useStudio();

  const doneJobs = jobs.filter((j) => j.has_video);
  const fallbackId =
    (activeJobId && doneJobs.some((j) => j.id === activeJobId) ? activeJobId : "") ||
    doneJobs[0]?.id ||
    "";

  useEffect(() => {
    if (jobId && jobId !== activeJobId) {
      setActiveJobId(jobId);
    }
  }, [jobId, activeJobId, setActiveJobId]);

  if (!jobId) {
    if (fallbackId) {
      return <Navigate to={`/editor/${fallbackId}`} replace />;
    }
    return (
      <Card
        title="Frame Editor · Pick an Episode"
        sub="Render a short in Shorts Studio first, or choose a rendered job from your Channel Library."
      >
        <Empty>
          <div style={{ marginBottom: 12 }}>No rendered videos are ready for frame editing yet.</div>
          <div className="row" style={{ justifyContent: "center", gap: 8 }}>
            <Btn variant="primary" onClick={() => navigate("/studio")}>
              Open Shorts Studio
            </Btn>
            <Btn variant="ghost" onClick={() => navigate("/library")}>
              Browse Channel Library
            </Btn>
          </div>
        </Empty>
      </Card>
    );
  }

  return (
    <FrameEditor
      jobs={jobs}
      activeJobId={jobId}
      onSelectJob={(id) => {
        setActiveJobId(id);
        navigate(`/editor/${id}`);
      }}
      onRefreshJobs={refreshJobs}
      notify={notify}
    />
  );
};
