import type { ReactNode, SVGProps } from "react"

/**
 * Staff workspace icons. Inline SVG keeps the sidebar and dashboard crisp at any
 * size without adding an icon package, and the map is local so the public site's
 * Icon component keeps its existing set.
 */
const icons: Record<string, ReactNode> = {
  dashboard: (
    <>
      <rect x="3" y="3" width="7" height="7" rx="1.6" />
      <rect x="14" y="3" width="7" height="7" rx="1.6" />
      <rect x="3" y="14" width="7" height="7" rx="1.6" />
      <rect x="14" y="14" width="7" height="7" rx="1.6" />
    </>
  ),
  catalogue: (
    <>
      <path d="M12 6.5C10.5 5 8.5 4.5 5 4.5v14c3.5 0 5.5.5 7 2 1.5-1.5 3.5-2 7-2v-14c-3.5 0-5.5.5-7 2Z" />
      <path d="M12 6.5v14" />
    </>
  ),
  circulation: (
    <>
      <path d="M4 9a8 8 0 0 1 13.7-3.7L20 8" />
      <path d="M20 4v4h-4" />
      <path d="M20 15a8 8 0 0 1-13.7 3.7L4 16" />
      <path d="M4 20v-4h4" />
    </>
  ),
  membership: (
    <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <circle cx="8.5" cy="11" r="2" />
      <path d="M5.5 16c.6-1.4 1.6-2 3-2s2.4.6 3 2" />
      <path d="M14 10h4M14 14h4" />
    </>
  ),
  tags: (
    <>
      <path d="M3 11V4h7l10 10-6 6L3 11Z" />
      <circle cx="7.5" cy="7.5" r="1" />
    </>
  ),
  archive: (
    <>
      <rect x="3" y="4" width="18" height="5" rx="1.5" />
      <path d="M5 9v10h14V9" />
      <path d="M9 13h6" />
    </>
  ),
  publishing: (
    <>
      <path d="M6 3h8l4 4v14H6V3Z" />
      <path d="M14 3v4h4" />
      <path d="M9 12h6M9 16h4" />
    </>
  ),
  reports: (
    <>
      <path d="M5 20v-6M11 20V8M17 20v-9" />
      <path d="M3 20h18" />
    </>
  ),
  administration: (
    <>
      <path d="M4 7h10M18 7h2M4 17h2M10 17h10" />
      <circle cx="16" cy="7" r="2" />
      <circle cx="8" cy="17" r="2" />
    </>
  ),
  accounts: (
    <>
      <circle cx="9" cy="8" r="3" />
      <path d="M3 20c0-3 2.5-5 6-5s6 2 6 5" />
      <path d="M16 5.5a3 3 0 0 1 0 5.8M18 15c2 .6 3 1.9 3 5" />
    </>
  ),
  audit: (
    <>
      <path d="M12 3 5 6v6c0 4.2 3 7.4 7 9 4-1.6 7-4.8 7-9V6l-7-3Z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),
  status: (
    <>
      <rect x="3" y="4" width="18" height="13" rx="2" />
      <path d="M8 21h8M12 17v4" />
      <path d="m6 13 3-3 3 2 3-4 3 5" />
    </>
  ),
  signout: (
    <>
      <path d="M10 4H5v16h5" />
      <path d="M14 8l4 4-4 4M8 12h10" />
    </>
  ),
  book: (
    <>
      <path d="M12 6.5C10.5 5 8.5 4.5 5 4.5v14c3.5 0 5.5.5 7 2 1.5-1.5 3.5-2 7-2v-14c-3.5 0-5.5.5-7 2Z" />
      <path d="M12 6.5v14" />
    </>
  ),
  video: (
    <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <path d="m10 9 5 3-5 3V9Z" />
    </>
  ),
  audio: <path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 11v2" />,
  journal: (
    <>
      <path d="M6 3h11v18H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" />
      <path d="M17 7h2a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-2" />
      <path d="M9 7h5M9 10.5h5M9 14h3" />
    </>
  ),
  members: (
    <>
      <circle cx="9" cy="8" r="3" />
      <path d="M3 20c0-3 2.5-5 6-5s6 2 6 5" />
      <path d="M16 5.5a3 3 0 0 1 0 5.8M18 15c2 .6 3 1.9 3 5" />
    </>
  ),
  overdue: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  holds: <path d="M6 4h12v17l-6-4-6 4V4Z" />,
  arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  trend: (
    <>
      <path d="m3 17 6-6 4 4 8-8" />
      <path d="M15 7h6v6" />
    </>
  ),
  check: <path d="m5 12 4 4L19 6" />,
}

type StaffIconProps = { name: string } & SVGProps<SVGSVGElement>

export function StaffIcon({ name, ...props }: StaffIconProps) {
  return (
    <svg
      aria-hidden="true"
      focusable="false"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      {...props}
    >
      {icons[name] ?? icons.dashboard}
    </svg>
  )
}
