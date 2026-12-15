"use client";

import React, { useState } from "react";
import { Loader2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface CreateWorkflowDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  isCreating: boolean;
  error: string | null;
  onCreate: (name: string, description: string | null) => void;
}

/**
 * Asks for the name and purpose of a new workflow.
 */
export const CreateWorkflowDialog: React.FC<CreateWorkflowDialogProps> = ({
  open,
  onOpenChange,
  isCreating,
  error,
  onCreate,
}) => {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const canCreate = name.trim() !== "" && !isCreating;
  const submit = () => canCreate && onCreate(name.trim(), description.trim() || null);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="text-sm">New workflow</DialogTitle>
          <DialogDescription className="text-xs">
            A workflow passes a text through several agents. Each step gets the answers of the
            steps linked into it; linked steps can also run side by side and merge again.
          </DialogDescription>
        </DialogHeader>
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
        >
          <div className="space-y-1">
            <Label className="text-xs font-medium text-zinc-700">Name</Label>
            <Input
              autoFocus
              value={name}
              maxLength={200}
              onChange={(event) => setName(event.target.value)}
              placeholder="e.g. Support ticket to reply"
              className="h-8 text-xs"
            />
          </div>
          <div className="space-y-1">
            <Label className="text-xs font-medium text-zinc-700">
              Description <span className="font-normal text-zinc-400">(optional)</span>
            </Label>
            <Input
              value={description}
              maxLength={2000}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="e.g. Summarizes a ticket, then drafts a polite reply"
              className="h-8 text-xs"
            />
          </div>
          {error && <p className="text-xs text-rose-600">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" size="sm" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" size="sm" disabled={!canCreate}>
              {isCreating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
              Create
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
