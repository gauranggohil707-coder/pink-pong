import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Loader2 } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { FileDropzone } from "../components/upload/FileDropzone";
import { uploadData } from "../lib/api";
import { getFriendlyErrorMessage, getValidationErrors } from "../lib/errors";

export function UploadPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [invoicesFile, setInvoicesFile] = useState<File | null>(null);
  const [transactionsFile, setTransactionsFile] = useState<File | null>(null);
  const [invoicesError, setInvoicesError] = useState<string | null>(null);
  const [transactionsError, setTransactionsError] = useState<string | null>(null);

  const uploadMutation = useMutation({
    mutationFn: ({
      invoices,
      transactions,
    }: {
      invoices: File;
      transactions: File;
    }) => uploadData(invoices, transactions),
    onSuccess: async () => {
      await queryClient.invalidateQueries();
      navigate("/dashboard");
    },
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!invoicesFile || !transactionsFile || uploadMutation.isPending) {
      return;
    }
    uploadMutation.mutate({
      invoices: invoicesFile,
      transactions: transactionsFile,
    });
  };

  const validationErrors = uploadMutation.error
    ? getValidationErrors(uploadMutation.error)
    : [];

  const canSubmit =
    Boolean(invoicesFile) && Boolean(transactionsFile) && !uploadMutation.isPending;

  return (
    <div className="mx-auto max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
          Upload your business data
        </h1>
        <p className="mt-2 text-sm text-slate-600 sm:text-base">
          Select your invoices and daily transactions CSV files to generate a
          cash-flow forecast and identify late-payment risks.
        </p>
      </div>

      {uploadMutation.isError && (
        <div className="mt-6">
          <ErrorBanner
            title={
              validationErrors.length > 0
                ? "Please fix these issues in your CSV files"
                : undefined
            }
            message={
              validationErrors.length > 0
                ? "Review the items below and upload the corrected file:"
                : getFriendlyErrorMessage(uploadMutation.error)
            }
            details={validationErrors.length > 0 ? validationErrors : undefined}
          />
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-6 space-y-6">
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          <FileDropzone
            id="invoices-csv"
            label="Invoices CSV"
            description="Customer invoices with due dates, amounts, and payment status."
            file={invoicesFile}
            sampleHref="/samples/invoices.csv"
            error={invoicesError}
            onFileSelect={(file) => {
              setInvoicesError(null);
              setInvoicesFile(file);
            }}
            onRemove={() => {
              setInvoicesFile(null);
              setInvoicesError(null);
            }}
            onInvalidFile={(msg) => setInvoicesError(msg)}
          />

          <FileDropzone
            id="transactions-csv"
            label="Transactions CSV"
            description="Daily cash inflows, outflows, and opening balance."
            file={transactionsFile}
            sampleHref="/samples/transactions.csv"
            error={transactionsError}
            onFileSelect={(file) => {
              setTransactionsError(null);
              setTransactionsFile(file);
            }}
            onRemove={() => {
              setTransactionsFile(null);
              setTransactionsError(null);
            }}
            onInvalidFile={(msg) => setTransactionsError(msg)}
          />
        </div>

        <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
          <button
            type="submit"
            disabled={!canSubmit}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:bg-indigo-300 sm:w-auto"
          >
            {uploadMutation.isPending ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Processing…</span>
              </>
            ) : (
              <span>Process data</span>
            )}
          </button>

          <Link
            to="/dashboard"
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-sm font-medium text-indigo-600 hover:text-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2"
          >
            <span>View dashboard with sample data</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </form>
    </div>
  );
}
