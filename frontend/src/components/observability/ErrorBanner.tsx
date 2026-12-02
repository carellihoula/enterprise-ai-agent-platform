"use client";

import React from "react";
import { AlertCircle } from "lucide-react";

interface ErrorBannerProps {
  message: string;
}

/**
 * Inline, non-intrusive error notice for failed observability queries.
 */
export const ErrorBanner: React.FC<ErrorBannerProps> = ({ message }) => (
  <div className="flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
    {message}
  </div>
);
