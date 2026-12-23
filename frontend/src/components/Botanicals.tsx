import React from 'react';

/** Minimal Twiggy Genie botanical emblem mark */
export function BrandLogo({ size = 38 }: { size?: number }) {
  return (
    <div
      style={{ width: size, height: size }}
      className="rounded-2xl bg-[#355C36] text-[#DCEFD0] flex items-center justify-center shrink-0 shadow-card"
    >
      <svg
        width={Math.round(size * 0.56)}
        height={Math.round(size * 0.56)}
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <path
          d="M19.5 4.5C12.5 4.5 6.5 8.5 5 16.5C8.5 16.5 11.5 15.5 14 13.5C16.5 11.5 18.5 8.5 19.5 4.5Z"
          stroke="currentColor"
          strokeWidth="1.75"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M5 19.5C7 16 10.5 12.5 15 9.5"
          stroke="#75B64A"
          strokeWidth="1.75"
          strokeLinecap="round"
        />
      </svg>
    </div>
  );
}

/** Soft organic sage leaf silhouette for hero/section corners */
export function LeafAccent({ className = '' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 180 180"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`pointer-events-none select-none ${className}`}
      aria-hidden="true"
    >
      <path
        d="M150 22C94 24 44 64 28 140C72 142 128 118 150 22Z"
        stroke="#75B64A"
        strokeOpacity="0.28"
        strokeWidth="1.6"
      />
      <path
        d="M28 140C64 106 102 74 148 25"
        stroke="#355C36"
        strokeOpacity="0.22"
        strokeWidth="1.3"
        strokeLinecap="round"
      />
      <path
        d="M66 106C68 88 74 74 84 62"
        stroke="#75B64A"
        strokeOpacity="0.22"
        strokeWidth="1.1"
        strokeLinecap="round"
      />
      <path
        d="M84 114C102 108 116 98 128 86"
        stroke="#75B64A"
        strokeOpacity="0.22"
        strokeWidth="1.1"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** Minimal organic sprig divider */
export function SprigDivider({ className = '' }: { className?: string }) {
  return (
    <div className={`flex items-center justify-center gap-3 ${className}`} aria-hidden="true">
      <span className="h-px w-12 bg-[#DCEFD0]" />
      <svg width="20" height="14" viewBox="0 0 20 14" fill="none">
        <path
          d="M18 2C11.5 2 6 5.5 4 12C8.5 12 14 9.5 18 2Z"
          stroke="#75B64A"
          strokeWidth="1.4"
          strokeLinejoin="round"
        />
        <path d="M2 13L13 5" stroke="#355C36" strokeWidth="1.2" strokeLinecap="round" />
      </svg>
      <span className="h-px w-12 bg-[#DCEFD0]" />
    </div>
  );
}

/** Standard Indian veg / egg / non-veg dietary indicator dot */
export function DietDot({ vegType, size = 'sm' }: { vegType: string; size?: 'sm' | 'md' }) {
  const color =
    vegType === 'veg' ? '#5E9A38' : vegType === 'egg' ? '#D4A017' : '#C25B4A';
  const dim = size === 'md' ? 'w-4 h-4' : 'w-3.5 h-3.5';
  const dot = size === 'md' ? 'w-2 h-2' : 'w-1.5 h-1.5';
  return (
    <span
      title={vegType === 'veg' ? 'Vegetarian' : vegType === 'egg' ? 'Eggetarian' : 'Non-Vegetarian'}
      className={`${dim} rounded-[4px] border flex items-center justify-center shrink-0 bg-white`}
      style={{ borderColor: color }}
    >
      <span className={`${dot} rounded-full`} style={{ backgroundColor: color }} />
    </span>
  );
}
