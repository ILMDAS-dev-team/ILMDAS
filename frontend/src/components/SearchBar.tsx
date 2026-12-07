"use client"

import { useState } from "react"
import Link from "next/link"
import { useLanguage } from "@/context/LanguageContext"
import type { PopularSearch } from "@/lib/website"

type SearchBarProps = {
  label: string
  placeholder: string
  buttonLabel: string
  popularSearches?: PopularSearch[]
  category?: string
  variant?: "hero" | "section"
  onSearch?: (query: string) => void
  initialValue?: string
}

export function SearchBar({
  label,
  placeholder,
  buttonLabel,
  popularSearches = [],
  category,
  variant = "hero",
  onSearch,
  initialValue = "",
}: SearchBarProps) {
  const { t } = useLanguage()
  const [query, setQuery] = useState(initialValue)

  const handleSubmit = (e: React.FormEvent) => {
    if (onSearch) {
      e.preventDefault()
      onSearch(query.trim())
    }
  }

  return (
    <div className={`search-bar search-bar--${variant}`}>
      <form
        onSubmit={handleSubmit}
        action={onSearch ? undefined : "/opac"}
        method={onSearch ? undefined : "get"}
        role="search"
      >
        <label className="search-bar-label" htmlFor={`search-${variant}`}>
          {label}
        </label>
        <div className="search-bar-row">
          <input
            id={`search-${variant}`}
            name="q"
            type="search"
            placeholder={placeholder}
            autoComplete="off"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {category ? <input type="hidden" name="category" value={category} /> : null}
          <button type="submit">{buttonLabel}</button>
        </div>
      </form>
      {popularSearches.length > 0 ? (
        <p className="popular-searches">
          <span>{t("hero.popular")}</span>
          {popularSearches.map((item) => (
            <Link
              key={`${item.label}-${item.query}`}
              href={`/opac?q=${encodeURIComponent(item.query)}`}
            >
              {item.label}
            </Link>
          ))}
        </p>
      ) : null}
    </div>
  )
}
