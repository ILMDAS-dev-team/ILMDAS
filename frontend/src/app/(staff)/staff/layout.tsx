"use client"

import Link from "next/link"
import { redirect, usePathname } from "next/navigation"
import { useEffect, useState, type ReactNode } from "react"
import { useAuth } from "@/context/AuthContext"
import AccessDenied from "@/components/AccessDenied"
import { LanguageSlot } from "@/components/LanguageSlot"
import {
  ROLE_DIGITAL_ARCHIVIST,
  ROLE_LIBRARIAN,
  ROLE_SYSTEM_ADMINISTRATOR,
  hasAnyRole,
  isSystemAdministrator,
  isStaff,
} from "@/lib/roles"

const baseLinks = [
  { href: "/staff", label: "Home" },
  { href: "/staff/catalogue", label: "Catalogue" },
  { href: "/staff/circulation", label: "Circulation" },
  { href: "/staff/membership", label: "Membership" },
  { href: "/staff/membership/reference-data", label: "Member categories" },
  { href: "/staff/archive", label: "Archive" },
  { href: "/staff/publishing", label: "Publishing" },
  { href: "/staff/reports", label: "Reports" },
  { href: "/staff/administration", label: "Administration" },
  { href: "/staff/accounts", label: "Staff accounts" },
  { href: "/staff/audit", label: "Audit log" },
  { href: "/staff/status", label: "IIIF status" },
  { href: "/logout", label: "Sign out" },
]

const ADMIN_ONLY_LINKS = new Set([
  "/staff/administration",
  "/staff/audit",
  "/staff/accounts",
  "/staff/membership/reference-data",
])

const EBOOK_CREATOR_ROLES = [ROLE_LIBRARIAN, ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR]

function matchesPath(pathname: string, href: string): boolean {
  if (href === "/logout") return false
  if (href === "/staff") return pathname === "/staff"
  return pathname === href || pathname.startsWith(`${href}/`)
}

/** The most specific link for the page, so a parent and its child are not both active. */
function activeHref(pathname: string, links: { href: string }[]): string | undefined {
  return links
    .filter((link) => matchesPath(pathname, link.href))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href
}

export default function StaffLayout({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const [links, setLinks] = useState(baseLinks)
  const pathname = usePathname()
  const currentHref = activeHref(pathname, links)

  useEffect(() => {
    if (loading || !user) return
    const admin = isSystemAdministrator(user)
    const staff = isStaff(user)
    const filtered = baseLinks.filter((link) => {
      if (ADMIN_ONLY_LINKS.has(link.href)) return admin
      return staff
    })
    setLinks(filtered)
  }, [loading, user])

  // Do not render children when loading or unauthenticated
  if (loading) {
    return (
      <div className="shell">
        <p>Loading...</p>
      </div>
    )
  }

  if (!user) {
    redirect("/login?next=/staff")
  }

  // Signed in without a staff role: show the denial instead of looping back to login.
  if (!isStaff(user)) {
    return (
      <div className="shell">
        <AccessDenied />
      </div>
    )
  }

  return (
    <div className="shell staff-app" data-shell="staff">
      <aside className="staff-sidebar">
        <div className="staff-sidebar-header">
          <h2>ILMDAS Staff</h2>
          <p>Library and archive workspace</p>
        </div>
        {hasAnyRole(user, EBOOK_CREATOR_ROLES) ? (
          <div className="staff-sidebar-quick">
            <Link
              href="/staff/catalogue"
              className="staff-sidebar-create"
              onClick={() => {
                // Already on the catalogue page: reset the form to a new e-book.
                window.dispatchEvent(new Event("ilmdas:new-ebook"))
              }}
            >
              <span aria-hidden="true">+</span> Create e-book
            </Link>
          </div>
        ) : null}
        <nav className="staff-sidebar-nav" aria-label="Staff">
          {links.map((link) => {
            const active = link.href === currentHref
            return (
              <Link
                key={link.href}
                href={link.href}
                className={active ? "active" : undefined}
                aria-current={active ? "page" : undefined}
              >
                {link.label}
              </Link>
            )
          })}
        </nav>
        <div className="staff-sidebar-footer">
          <LanguageSlot />
        </div>
      </aside>
      <main className="staff-main">{children}</main>
    </div>
  )
}
