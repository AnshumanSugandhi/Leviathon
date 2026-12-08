import React from "react";
import { api } from "../api/client";
import { SkillsHub } from "../components/SkillsHub";
import { useStudio } from "../context/StudioContext";

export const SkillsPage: React.FC = () => {
  const { skills, selectedSkills, setSelectedSkills, toggleSkill, refreshSkills, notify } = useStudio();

  return (
    <SkillsHub
      skills={skills}
      selected={selectedSkills}
      onToggle={toggleSkill}
      onUpload={async (file) => {
        try {
          const res = await api.uploadSkill(file);
          notify(`Uploaded ${res.skill.name}`, "ok");
          await refreshSkills();
          setSelectedSkills((prev) => [...new Set([...prev, res.skill.id])]);
        } catch (e) {
          notify(String(e), "err");
        }
      }}
      onReplicateFromReference={async (file) => {
        try {
          const res = await api.replicateSkillFromReference(file);
          notify(
            `Created skill "${res.skill.name}" (${res.preset.set_id} · ${res.preset.light})`,
            "ok",
          );
          await refreshSkills();
          setSelectedSkills((prev) => [...new Set([...prev, res.skill.id])]);
        } catch (e) {
          notify(String(e), "err");
        }
      }}
      onDelete={async (id) => {
        try {
          await api.deleteSkill(id);
          notify(`Removed uploaded skill ${id}`, "ok");
          await refreshSkills();
        } catch (e) {
          notify(String(e), "err");
        }
      }}
    />
  );
};
