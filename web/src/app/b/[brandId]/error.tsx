"use client";

export default function PageError({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-[#f3c1c1] bg-[#fff5f5] p-6">
      <h1 className="font-semibold text-[#8a1c1c]">This page couldn&apos;t load</h1>
      <p className="mt-1 text-sm text-[#8a1c1c]">{error.message}</p>
      <button type="button" onClick={reset} className="mt-4 rounded-md bg-accent px-3 py-1.5 text-sm text-white">
        Try again
      </button>
    </div>
  );
}
