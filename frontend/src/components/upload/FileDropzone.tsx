import { useRef, useState } from "react";
import { Download, FileSpreadsheet, UploadCloud, X } from "lucide-react";

interface FileDropzoneProps {
  id: string;
  label: string;
  description: string;
  file: File | null;
  sampleHref: string;
  error?: string | null;
  onFileSelect: (file: File) => void;
  onRemove: () => void;
  onInvalidFile: (message: string) => void;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const kb = bytes / 1024;
  if (kb < 1024) {
    return `${kb.toFixed(1)} KB`;
  }
  return `${(kb / 1024).toFixed(1)} MB`;
}

function isCsvFile(file: File): boolean {
  return file.name.toLowerCase().endsWith(".csv");
}

export function FileDropzone({
  id,
  label,
  description,
  file,
  sampleHref,
  error,
  onFileSelect,
  onRemove,
  onInvalidFile,
}: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleCandidateFile = (candidate: File | undefined) => {
    if (!candidate) return;
    if (!isCsvFile(candidate)) {
      onInvalidFile(`"${candidate.name}" is not a CSV file. Please upload a .csv file.`);
      return;
    }
    onFileSelect(candidate);
  };

  return (
    <div className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-sm font-semibold text-slate-900">
          {label}
        </label>
        <a
          href={sampleHref}
          download
          className="inline-flex items-center gap-1 rounded text-xs font-medium text-indigo-600 hover:text-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          Download sample
        </a>
      </div>

      <p className="mt-1 text-xs text-slate-500">{description}</p>

      <input
        ref={inputRef}
        id={id}
        type="file"
        accept=".csv,text/csv"
        className="sr-only"
        onChange={(e) => {
          handleCandidateFile(e.target.files?.[0]);
          e.target.value = "";
        }}
      />

      {!file ? (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            handleCandidateFile(e.dataTransfer.files?.[0]);
          }}
          className={`mt-4 flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-8 text-center transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2 ${
            isDragging
              ? "border-indigo-600 bg-indigo-50/50"
              : "border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-slate-50"
          }`}
        >
          <UploadCloud
            className="h-8 w-8 text-indigo-600"
            aria-hidden="true"
          />
          <span className="mt-2 text-sm font-medium text-slate-700">
            Drop your CSV here, or{" "}
            <span className="text-indigo-600 underline">browse</span>
          </span>
          <span className="mt-1 text-xs text-slate-500">
            Only .csv files accepted
          </span>
        </button>
      ) : (
        <div className="mt-4 flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3.5">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
              <FileSpreadsheet className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-slate-900">
                {file.name}
              </p>
              <p className="text-xs tabular-nums text-slate-500">
                {formatFileSize(file.size)}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onRemove}
            aria-label={`Remove ${label}`}
            className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-200/70 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
            Remove
          </button>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-2 text-xs font-medium text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}
