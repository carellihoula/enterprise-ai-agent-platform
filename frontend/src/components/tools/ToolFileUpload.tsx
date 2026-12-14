import React, { useRef } from "react";
import { useMutation } from "@tanstack/react-query";
import { FileUp, Loader2, Paperclip } from "lucide-react";
import { uploadChatAttachment } from "@/lib/api";
import { Button } from "@/components/ui/button";

/** File types each file tool reads; tools not listed accept what the upload endpoint accepts. */
const ACCEPTED_FILES: Record<string, string> = {
  extract_pdf_text: ".pdf",
  parse_csv_excel: ".csv,.tsv,.txt,.xlsx",
  analyze_spreadsheet: ".csv,.xlsx",
};

interface ToolFileUploadProps {
  toolName: string;
  /** Name of the file currently passed to the tool, if any. */
  fileName: string | null;
  onUploaded: (attachmentId: string, fileName: string) => void;
}

/**
 * Uploads a file as an attachment so a file tool can be tried on it through `attachment_id`.
 */
export const ToolFileUpload: React.FC<ToolFileUploadProps> = ({ toolName, fileName, onUploaded }) => {
  const input = useRef<HTMLInputElement>(null);
  const upload = useMutation({
    mutationFn: (file: File) => uploadChatAttachment(file),
    onSuccess: (attachment) => onUploaded(attachment.id, attachment.filename),
  });
  const accept = ACCEPTED_FILES[toolName];

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-dashed border-zinc-300 bg-zinc-50/60 px-3 py-2.5">
      <input
        ref={input}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) upload.mutate(file);
          e.target.value = "";
        }}
      />
      <Button
        variant="outline"
        size="sm"
        className="gap-1.5 text-xs"
        disabled={upload.isPending}
        onClick={() => input.current?.click()}
      >
        {upload.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileUp className="h-3.5 w-3.5" />}
        {fileName ? "Use another file" : "Upload a file"}
      </Button>
      {fileName ? (
        <span className="flex min-w-0 items-center gap-1.5 text-xs text-zinc-700">
          <Paperclip className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
          <span className="truncate">{fileName}</span>
        </span>
      ) : (
        <span className="text-xs text-zinc-500">
          {accept ? `${accept.replaceAll(",", ", ")} · ` : ""}5 MB max. Its ID is put in the arguments for you.
        </span>
      )}
      {upload.error && <span className="w-full text-xs text-rose-600">{upload.error.message}</span>}
    </div>
  );
};
