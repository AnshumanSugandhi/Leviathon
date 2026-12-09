import React from "react";
import { CatalogCharacterItem } from "../api/client";
import { CastWardrobeForm } from "./CastWardrobeForm";
import { Pill } from "./ui";

export interface CastEditorModalProps {
  open: boolean;
  initial?: CatalogCharacterItem | null;
  canDelete?: boolean;
  onClose: () => void;
  onSaved: (character: CatalogCharacterItem) => void;
  onDeleted?: (charId: string) => void;
}

export const CastEditorModal: React.FC<CastEditorModalProps> = ({
  open,
  initial,
  canDelete = true,
  onClose,
  onSaved,
  onDeleted,
}) => {
  if (!open) return null;
  const isEditing = Boolean(initial?.id);

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal-sheet" style={{ maxWidth: 860 }} onClick={(e) => e.stopPropagation()}>
        <div className="row-between" style={{ marginBottom: 14 }}>
          <div className="row" style={{ gap: 8 }}>
            <strong style={{ fontSize: 16 }}>
              {isEditing ? `Edit Character · ${initial?.name}` : "Create 3D Roundfolk Character"}
            </strong>
            <Pill tone="accent">Wardrobe Studio</Pill>
          </div>
          <button type="button" className="btn btn-sm btn-ghost" onClick={onClose}>
            ✕ Close
          </button>
        </div>

        <CastWardrobeForm
          initial={initial}
          canDelete={canDelete}
          layout="horizontal"
          onCancel={onClose}
          onSaved={(saved) => {
            onSaved(saved);
            onClose();
          }}
          onDeleted={(deletedId) => {
            onDeleted?.(deletedId);
            onClose();
          }}
        />
      </div>
    </div>
  );
};
