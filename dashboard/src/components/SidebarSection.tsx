"use client";

import { useState } from "react";

// A collapsible group in the side menu. Children can be server-rendered.
export function SidebarSection({
  title,
  icon,
  defaultOpen = true,
  children,
}: {
  title: string;
  icon?: React.ReactNode;
  defaultOpen?: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div className={`flex flex-col px-2 ${open ? "min-h-0 flex-1" : ""}`}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm font-medium text-zinc-200 transition-colors hover:bg-zinc-800/70"
      >
        {icon}
        <span>{title}</span>
        <svg
          viewBox="0 0 16 16"
          aria-hidden
          className={`ml-auto size-3.5 text-zinc-500 transition-transform ${open ? "rotate-90" : ""}`}
        >
          <path
            d="M6 3.5 10.5 8 6 12.5"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>
      {open && (
        <div className="mt-1 ml-3.5 flex min-h-0 flex-1 flex-col border-l border-zinc-800 pl-2">
          {children}
        </div>
      )}
    </div>
  );
}
