import React from "react";
import { WatermarkRemover } from "../components/WatermarkRemover";
import { useStudio } from "../context/StudioContext";

export const ToolsPage: React.FC = () => {
  const { notify } = useStudio();
  return <WatermarkRemover notify={notify} />;
};
