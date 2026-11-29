// Small line-icon set (1.6px stroke, 20px grid) replacing emoji in controls.
const PATHS = {
  back: <path d="M12.5 4 6.5 10l6 6" />,
  send: <path d="M3.5 10h12m0 0-4.5-4.5M15.5 10 11 14.5" />,
  arrowUp: <path d="M10 16V4m0 0L5.5 8.5M10 4l4.5 4.5" />,
  plus: <path d="M10 4v12M4 10h12" />,
  close: <path d="M5 5l10 10M15 5 5 15" />,
  check: <path d="M4.5 10.5 8 14l7.5-8" />,
  search: (
    <>
      <circle cx="9" cy="9" r="5.2" />
      <path d="m13 13 3.5 3.5" />
    </>
  ),
  speaker: (
    <>
      <path d="M4 8v4h3l4 3.5v-11L7 8H4Z" />
      <path d="M14 7.5a3.5 3.5 0 0 1 0 5M15.8 5.5a6.4 6.4 0 0 1 0 9" />
    </>
  ),
  speakerOff: (
    <>
      <path d="M4 8v4h3l4 3.5v-11L7 8H4Z" />
      <path d="m14 8 4 4m0-4-4 4" />
    </>
  ),
  scroll: (
    <>
      <path d="M6 3.5h8.5a2 2 0 0 1 2 2V7h-3" />
      <path d="M13.5 7v8.5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V14h3" />
      <path d="M6 3.5a2 2 0 0 0-2 2V14M8 8h3M8 11h3" />
    </>
  ),
  sparkle: <path d="M10 2.5c.6 3.6 1.9 4.9 5.5 5.5-3.6.6-4.9 1.9-5.5 5.5-.6-3.6-1.9-4.9-5.5-5.5 3.6-.6 4.9-1.9 5.5-5.5ZM15.5 13c.3 1.6.9 2.2 2.5 2.5-1.6.3-2.2.9-2.5 2.5-.3-1.6-.9-2.2-2.5-2.5 1.6-.3 2.2-.9 2.5-2.5Z" />,
  book: (
    <>
      <path d="M3.5 4.5c2.4-.8 4.6-.6 6.5.8v11c-1.9-1.4-4.1-1.6-6.5-.8v-11Z" />
      <path d="M16.5 4.5c-2.4-.8-4.6-.6-6.5.8v11c1.9-1.4 4.1-1.6 6.5-.8v-11Z" />
    </>
  ),
  grid: (
    <>
      <rect x="3.5" y="3.5" width="5" height="5" rx="1" />
      <rect x="11.5" y="3.5" width="5" height="5" rx="1" />
      <rect x="3.5" y="11.5" width="5" height="5" rx="1" />
      <rect x="11.5" y="11.5" width="5" height="5" rx="1" />
    </>
  ),
  constellation: (
    <>
      <circle cx="5" cy="6" r="1.6" />
      <circle cx="15" cy="5" r="1.6" />
      <circle cx="10" cy="14.5" r="1.6" />
      <path d="M6.5 6.2 13.4 5.2M5.8 7.4l3.4 5.7M14.3 6.5l-3.5 6.6" />
    </>
  ),
  users: (
    <>
      <circle cx="7.5" cy="7" r="2.8" />
      <path d="M2.5 16c.6-2.8 2.6-4.3 5-4.3s4.4 1.5 5 4.3" />
      <path d="M13 4.6a2.6 2.6 0 0 1 0 5M14.5 11.9c1.6.5 2.6 1.8 3 4.1" />
    </>
  ),
  globe: (
    <>
      <circle cx="10" cy="10" r="6.5" />
      <path d="M3.5 10h13M10 3.5c-2.2 2.4-2.2 10.6 0 13M10 3.5c2.2 2.4 2.2 10.6 0 13" />
    </>
  ),
  upload: <path d="M10 13V3.5m0 0L6 7.5m4-4 4 4M4 13v2a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-2" />,
  logout: <path d="M8 16.5H5a1.5 1.5 0 0 1-1.5-1.5V5A1.5 1.5 0 0 1 5 3.5h3M13 13.5 16.5 10 13 6.5M16.5 10H8" />,
  trash: <path d="M4 6h12M8 6V4.5h4V6M5.5 6l.7 9.5a1.5 1.5 0 0 0 1.5 1.4h4.6a1.5 1.5 0 0 0 1.5-1.4L14.5 6" />,
  eye: (
    <>
      <path d="M2 10s3-5.5 8-5.5S18 10 18 10s-3 5.5-8 5.5S2 10 2 10Z" />
      <circle cx="10" cy="10" r="2.3" />
    </>
  ),
  eyeOff: (
    <>
      <path d="M8.2 4.7c.6-.1 1.2-.2 1.8-.2 5 0 8 5.5 8 5.5a14 14 0 0 1-2.2 2.9M5.4 5.9C3.2 7.4 2 10 2 10s3 5.5 8 5.5c1.4 0 2.7-.4 3.8-1" />
      <path d="M3 3l14 14" />
    </>
  ),
  chevronDown: <path d="m5 7.5 5 5 5-5" />,
};

export default function Icon({ name, size = 16, className = "", strokeWidth = 1.6, ...rest }) {
  return (
    <svg
      viewBox="0 0 20 20"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={`icon ${className}`}
      {...rest}
    >
      {PATHS[name]}
    </svg>
  );
}
