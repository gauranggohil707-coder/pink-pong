import { AlertCircle } from "lucide-react";
import type { ReactNode } from "react";

interface ErrorBannerProps {
  title?: string;
  message: string;
  details?: string[];
  action?: ReactNode;
}

export function ErrorBanner({
  title,
  message,
  details,
  action,
}: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900"
    >
      <div className="flex items-start gap-3">
        <AlertCircle
          className="mt-0.5 h-5 w-5 shrink-0 text-red-600"
          aria-hidden="true"
        />
        <div className="flex-1">
          {title && <p className="font-semibold text-red-900">{title}</p>}
          <p className={title ? "mt-1 text-red-800" : "font-medium text-red-900"}>
            {message}
          </p>
          {details && details.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-red-800">
              {details.map((item, index) => (
                <li key={`${item}-${index}`}>{item}</li>
              ))}
            </ul>
          )}
          {action && <div className="mt-3">{action}</div>}
        </div>
      </div>
    </div>
  );
}
