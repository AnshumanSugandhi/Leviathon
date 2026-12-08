import React from "react";
import { useNavigate } from "react-router-dom";
import { StudioWorkspace } from "../components/StudioWorkspace";
import { useChannel } from "../context/ChannelContext";
import { useStudio } from "../context/StudioContext";

export const StudioPage: React.FC = () => {
  const navigate = useNavigate();
  const { activeChannel, channelPresets } = useChannel();
  const {
    skills,
    selectedSkills,
    toggleSkill,
    jobs,
    setActiveJobId,
    refreshJobs,
    showRemoteGpu,
    notify,
  } = useStudio();

  return (
    <StudioWorkspace
      skills={skills}
      selectedSkills={selectedSkills}
      onToggleSkill={toggleSkill}
      jobs={jobs}
      latestJob={jobs[0]}
      activeChannel={activeChannel}
      channelPresets={channelPresets}
      showRemoteGpu={showRemoteGpu}
      onLaunched={(job) => {
        setActiveJobId(job.id);
        refreshJobs();
      }}
      onRefreshJobs={refreshJobs}
      onOpenEditor={(jobId) => {
        setActiveJobId(jobId);
        navigate(`/editor/${jobId}`);
      }}
      notify={notify}
    />
  );
};
