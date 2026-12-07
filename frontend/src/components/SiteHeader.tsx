"use client"

import Image from "next/image"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useEffect, useRef, useState } from "react"
import { Icon } from "@/components/Icon"
import { LanguageSlot } from "@/components/LanguageSlot"
import { useAuth } from "@/context/AuthContext"
import { useLanguage } from "@/context/LanguageContext"
import { BRAND_LOGO, PROJECT_FULL_NAME, PROJECT_NAME, PROJECT_ORGANISATION } from "@/lib/brand"
import type { AuthUser } from "@/lib/roles"

export type NavLink = { href: string; label: string; translationKey?: string }

const NAV_KEYS: Record<string, string> = {
  "/": "nav.home",
  "/catalogue": "nav.catalogue",
  "/archive": "nav.archive",
  "/membership": "nav.membership",
  "/about": "nav.about",
}

export function SiteHeader({ links }: { links: NavLink[] }) {
  const pathname = usePathname()
  const { t } = useLanguage()
  const [open, setOpen] = useState(false)

  useEffect(() => {
    setOpen(false)
  }, [pathname])

  return (
    <>
      <a className="skip-link" href="#main-content">
        {t("nav.skip")}
      </a>
      <header className="site-header">
        <div className="site-header-inner">
          <Link className="brand" href="/" aria-label={`${PROJECT_FULL_NAME} home`}>
            <Image src={BRAND_LOGO} alt={`${PROJECT_NAME} logo`} width={96} height={96} priority />
            <span className="brand-text">
              <strong>{PROJECT_NAME}</strong>
              <small>{PROJECT_ORGANISATION}</small>
            </span>
          </Link>

          <button
            type="button"
            className="nav-toggle"
            aria-expanded={open}
            aria-controls="primary-navigation"
            aria-label={t("nav.menu")}
            onClick={() => setOpen((value) => !value)}
          >
            <Icon name={open ? "close" : "menu"} width={22} height={22} />
          </button>

          <nav
            id="primary-navigation"
            className={`site-nav${open ? " site-nav--open" : ""}`}
            aria-label="Public"
          >
            <ul>
              {links.map((link) => {
                // Section links stay highlighted on their sub-pages, e.g. /catalogue/12.
                const active =
                  pathname === link.href ||
                  (link.href !== "/" && pathname.startsWith(`${link.href}/`))
                return (
                  <li key={link.href}>
                    <Link href={link.href} aria-current={active ? "page" : undefined}>
                      {t(link.translationKey ?? NAV_KEYS[link.href] ?? "") || link.label}
                    </Link>
                  </li>
                )
              })}
            </ul>
          </nav>

          <div className="site-header-actions">
            <LanguageSlot />
            <AccountSlot />
          </div>
        </div>
      </header>
    </>
  )
}

export function displayName(user: AuthUser): string {
  const full = [user.first_name, user.last_name].filter(Boolean).join(" ").trim()
  return full || user.username
}

export function initials(user: AuthUser): string {
  const parts = [user.first_name, user.last_name].filter((part): part is string => !!part?.trim())
  const source = parts.length ? parts : [user.username]
  return source
    .slice(0, 2)
    .map((part) => part.trim().charAt(0).toUpperCase())
    .join("")
}

// Signed out: the "Sign in" button. Signed in: the user's name with an account menu.
function AccountSlot() {
  const { user, loading, isStaff } = useAuth()
  const { t } = useLanguage()
  const pathname = usePathname()
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setOpen(false)
  }, [pathname])

  useEffect(() => {
    if (!open) return
    function onPointerDown(event: MouseEvent) {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false)
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false)
    }
    document.addEventListener("mousedown", onPointerDown)
    document.addEventListener("keydown", onKeyDown)
    return () => {
      document.removeEventListener("mousedown", onPointerDown)
      document.removeEventListener("keydown", onKeyDown)
    }
  }, [open])

  if (loading) {
    // Same footprint as the button, so signed-in visitors don't see "Sign in" flash.
    return <span className="account-placeholder" aria-hidden="true" />
  }

  if (!user) {
    return (
      <Link className="button button--dark" href="/login">
        {t("nav.signIn")}
      </Link>
    )
  }

  const name = displayName(user)
  return (
    <div className="account-menu" ref={containerRef}>
      <button
        type="button"
        className="account-menu-toggle"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls="account-menu-list"
        aria-label={`${t("nav.account")}: ${name}`}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="account-avatar" aria-hidden="true">
          {initials(user)}
        </span>
        <span className="account-name">{name}</span>
      </button>
      {open ? (
        <ul id="account-menu-list" className="account-menu-list" role="menu">
          <li role="none" className="account-menu-identity">
            <strong>{name}</strong>
            {user.email ? <small>{user.email}</small> : null}
          </li>
          <li role="none">
            <Link role="menuitem" href="/account">
              {t("nav.profile")}
            </Link>
          </li>
          {isStaff() ? (
            <li role="none">
              <Link role="menuitem" href="/staff">
                {t("nav.staffPortal")}
              </Link>
            </li>
          ) : null}
          <li role="none">
            <Link role="menuitem" href="/logout">
              {t("nav.signOut")}
            </Link>
          </li>
        </ul>
      ) : null}
    </div>
  )
}
