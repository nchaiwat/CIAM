"use client";

import React, { useEffect, useRef, useState } from "react";
import { Calendar, X } from "lucide-react";

interface DateInputDMYProps {
  /** ISO date string YYYY-MM-DD or empty string */
  value: string;
  /** Emits ISO date string YYYY-MM-DD or empty string */
  onChange: (isoDate: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  className?: string;
}

export function isoToDmy(iso?: string | null): string {
  if (!iso) return "";
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim());
  if (!m) return "";
  return `${m[3]}/${m[2]}/${m[1]}`;
}

export function dmyToIso(dmy?: string | null): string | null {
  if (!dmy) return null;
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(dmy.trim());
  if (!m) return null;
  const day = Number(m[1]);
  const month = Number(m[2]);
  const year = Number(m[3]);
  if (year < 1900 || year > 2199 || month < 1 || month > 12 || day < 1 || day > 31) {
    return null;
  }
  const dt = new Date(year, month - 1, day);
  if (
    dt.getFullYear() !== year ||
    dt.getMonth() !== month - 1 ||
    dt.getDate() !== day
  ) {
    return null;
  }
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function formatDmyDigits(raw: string): string {
  const digits = raw.replace(/\D/g, "").slice(0, 8);
  if (digits.length <= 2) return digits;
  if (digits.length <= 4) return `${digits.slice(0, 2)}/${digits.slice(2)}`;
  return `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`;
}

export default function DateInputDMY({
  value,
  onChange,
  placeholder = "dd/mm/yyyy",
  ariaLabel = "วันที่ (dd/mm/yyyy)",
  className = "",
}: DateInputDMYProps) {
  const [draft, setDraft] = useState<string>(() => isoToDmy(value));
  const [invalid, setInvalid] = useState(false);
  const nativePickerRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    setDraft(isoToDmy(value));
    setInvalid(false);
  }, [value]);

  const handleTextChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const formatted = formatDmyDigits(e.target.value);
    setDraft(formatted);
    setInvalid(false);

    if (formatted === "") {
      if (value !== "") onChange("");
      return;
    }

    if (formatted.length === 10) {
      const iso = dmyToIso(formatted);
      if (iso) {
        if (iso !== value) onChange(iso);
      } else {
        setInvalid(true);
      }
    }
  };

  const handleBlur = () => {
    if (!draft.trim()) {
      setInvalid(false);
      if (value !== "") onChange("");
      return;
    }
    const iso = dmyToIso(draft);
    if (iso) {
      setInvalid(false);
      if (iso !== value) onChange(iso);
    } else {
      // Revert to last valid value after flagging briefly
      setInvalid(true);
      setTimeout(() => {
        setDraft(isoToDmy(value));
        setInvalid(false);
      }, 600);
    }
  };

  const handleClear = () => {
    setDraft("");
    setInvalid(false);
    onChange("");
  };

  const handleNativeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const iso = e.target.value || "";
    setDraft(isoToDmy(iso));
    setInvalid(false);
    onChange(iso);
  };

  const openNativePicker = () => {
    const el = nativePickerRef.current;
    if (!el) return;
    try {
      if (typeof el.showPicker === "function") {
        el.showPicker();
      } else {
        el.focus();
        el.click();
      }
    } catch {
      el.focus();
    }
  };

  return (
    <div
      className={`relative inline-flex items-center bg-white border rounded text-xs font-mono text-slate-800 transition ${
        invalid
          ? "border-rose-500 ring-1 ring-rose-300"
          : "border-slate-300 focus-within:border-blue-600 focus-within:ring-1 focus-within:ring-blue-200"
      } ${className}`}
    >
      <input
        type="text"
        inputMode="numeric"
        maxLength={10}
        value={draft}
        onChange={handleTextChange}
        onBlur={handleBlur}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className="w-[96px] pl-2 pr-1 py-1 bg-transparent text-xs font-mono text-slate-800 placeholder:text-slate-400 focus:outline-none"
      />

      {(draft || value) && (
        <button
          type="button"
          onClick={handleClear}
          title="ล้างวันที่"
          aria-label="ล้างวันที่"
          className="p-0.5 text-slate-400 hover:text-slate-700 cursor-pointer"
        >
          <X className="w-3 h-3" />
        </button>
      )}

      <div className="relative flex items-center pr-1.5 pl-0.5">
        <button
          type="button"
          onClick={openNativePicker}
          title="เลือกวันที่จากปฏิทิน"
          aria-label="เลือกวันที่จากปฏิทิน"
          className="p-0.5 text-slate-500 hover:text-blue-700 cursor-pointer"
        >
          <Calendar className="w-3.5 h-3.5" />
        </button>
        <input
          ref={nativePickerRef}
          type="date"
          tabIndex={-1}
          aria-hidden="true"
          value={value || ""}
          onChange={handleNativeChange}
          className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
        />
      </div>
    </div>
  );
}
