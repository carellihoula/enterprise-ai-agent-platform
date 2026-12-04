import React, { useRef, useState } from "react";
import { Loader2, UploadCloud } from "lucide-react";
import { cn } from "@/lib/utils";
import type { KnowledgeUploadResult } from "@/types/knowledge";

interface DocumentUploadZoneProps {
  onUpload: (file: File) => Promise<KnowledgeUploadResult>;
}

const ACCEPTED_EXTENSIONS = [".pdf", ".md", ".markdown", ".odt", ".csv", ".xlsx", ".xls"];

interface UploadNotice {
  filename: string;
  message: string;
  tone: "error" | "info";
}

/**
 * Drag-and-drop area that uploads files one by one and reports rejected or duplicate files.
 */
export const DocumentUploadZone: React.FC<DocumentUploadZoneProps> = ({ onUpload }) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadingName, setUploadingName] = useState<string | null>(null);
  const [notices, setNotices] = useState<UploadNotice[]>([]);

  const uploadFiles = async (files: File[]) => {
    const collected: UploadNotice[] = [];
    for (const file of files) {
      const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
      if (!ACCEPTED_EXTENSIONS.includes(extension)) {
        collected.push({ filename: file.name, message: "Unsupported file type.", tone: "error" });
        continue;
      }
      setUploadingName(file.name);
      try {
        const result = await onUpload(file);
        if (result.duplicate) {
          collected.push({
            filename: file.name,
            message: "Already in this knowledge base, not processed again.",
            tone: "info",
          });
        }
      } catch (err) {
        collected.push({
          filename: file.name,
          message: err instanceof Error ? err.message : "Upload failed.",
          tone: "error",
        });
      }
    }
    setUploadingName(null);
    setNotices(collected);
  };

  const onDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    void uploadFiles(Array.from(event.dataTransfer.files));
  };

  return (
    <div className="space-y-2">
      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
        }}
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={onDrop}
        className={cn(
          "flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-md border border-dashed px-4 py-6 text-center transition-colors",
          isDragging ? "border-zinc-900 bg-zinc-50" : "border-zinc-300 hover:border-zinc-400",
        )}
      >
        {uploadingName ? (
          <Loader2 className="h-5 w-5 animate-spin text-zinc-500" />
        ) : (
          <UploadCloud className="h-5 w-5 text-zinc-400" />
        )}
        <p className="text-xs font-medium text-zinc-800">
          {uploadingName ? `Uploading ${uploadingName}…` : "Drop files here or click to browse"}
        </p>
        <p className="text-[11px] text-zinc-500">PDF, Markdown, ODT, CSV or Excel, up to 25 MB each</p>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPTED_EXTENSIONS.join(",")}
          className="hidden"
          onChange={(event) => {
            void uploadFiles(Array.from(event.target.files ?? []));
            event.target.value = "";
          }}
        />
      </div>
      {notices.length > 0 && (
        <ul className="space-y-1">
          {notices.map((notice) => (
            <li
              key={`${notice.filename}-${notice.message}`}
              className={cn("text-[11px]", notice.tone === "error" ? "text-red-600" : "text-zinc-500")}
            >
              <span className="font-medium">{notice.filename}</span>: {notice.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};
