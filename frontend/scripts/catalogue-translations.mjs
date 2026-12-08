#!/usr/bin/env node
/**
 * Catalogue translations as a review sheet (CSV) and back.
 *
 *   npm run translations:export                 # writes docs/translations/catalogue.csv
 *   npm run translations:import -- <file.csv>   # applies the "corrected" columns
 *
 * The sheet has one row per text: key, English, the current Afaan Oromoo and Amharic text,
 * and an empty "corrected" column for each. Reviewers fill in only what should change.
 * Import writes non-empty corrections into src/locales/catalogue/{om,am}.json, checks
 * that every {placeholder} in the English text is kept, and reports what changed.
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { dirname, join, resolve } from "node:path"
import { fileURLToPath } from "node:url"

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), "..")
const localeDir = join(frontend, "src/locales/catalogue")
const defaultSheet = resolve(frontend, "../docs/translations/catalogue.csv")
const HEADER = [
  "key",
  "english",
  "afaan_oromoo",
  "afaan_oromoo_corrected",
  "amharic",
  "amharic_corrected",
]

function load(lang) {
  return JSON.parse(readFileSync(join(localeDir, `${lang}.json`), "utf8"))
}

function save(lang, entries) {
  writeFileSync(join(localeDir, `${lang}.json`), JSON.stringify(entries, null, 2) + "\n", "utf8")
}

function csvCell(value) {
  const text = String(value ?? "")
  return /[",\n\r]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

/** RFC 4180 rows: quoted cells, doubled quotes, line breaks inside quotes. */
function parseCsv(text) {
  const rows = []
  let row = []
  let cell = ""
  let quoted = false
  for (let i = 0; i < text.length; i++) {
    const char = text[i]
    if (quoted) {
      if (char === '"' && text[i + 1] === '"') {
        cell += '"'
        i++
      } else if (char === '"') {
        quoted = false
      } else {
        cell += char
      }
    } else if (char === '"') {
      quoted = true
    } else if (char === ",") {
      row.push(cell)
      cell = ""
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && text[i + 1] === "\n") i++
      row.push(cell)
      rows.push(row)
      row = []
      cell = ""
    } else {
      cell += char
    }
  }
  if (cell || row.length) {
    row.push(cell)
    rows.push(row)
  }
  return rows.filter((r) => r.some((c) => c.trim()))
}

const placeholders = (text) =>
  [...text.matchAll(/\{(\w+)\}/g)]
    .map((m) => m[1])
    .sort()
    .join(",")

function exportSheet(path) {
  const en = load("en")
  const om = load("om")
  const am = load("am")
  const lines = [HEADER.join(",")]
  for (const key of Object.keys(en)) {
    lines.push([key, en[key], om[key], "", am[key], ""].map(csvCell).join(","))
  }
  mkdirSync(dirname(path), { recursive: true })
  // A byte-order mark so Excel opens the Ge'ez script as UTF-8.
  writeFileSync(path, "﻿" + lines.join("\r\n") + "\r\n", "utf8")
  console.log(`Wrote ${lines.length - 1} rows to ${path}`)
}

function importSheet(path) {
  const rows = parseCsv(readFileSync(path, "utf8").replace(/^﻿/, ""))
  const header = rows.shift().map((cell) => cell.trim())
  const column = (name) => {
    const index = header.indexOf(name)
    if (index < 0) throw new Error(`The sheet has no "${name}" column.`)
    return index
  }
  const en = load("en")
  const targets = {
    om: { entries: load("om"), column: column("afaan_oromoo_corrected") },
    am: { entries: load("am"), column: column("amharic_corrected") },
  }
  const keyColumn = column("key")
  const problems = []
  let changed = 0
  for (const row of rows) {
    const key = row[keyColumn]?.trim()
    if (!key) continue
    if (!(key in en)) {
      problems.push(`Unknown key: ${key}`)
      continue
    }
    for (const [lang, target] of Object.entries(targets)) {
      const corrected = row[target.column]?.trim()
      if (!corrected || corrected === target.entries[key]) continue
      if (placeholders(corrected) !== placeholders(en[key])) {
        problems.push(`${lang} ${key}: keep the placeholders ${placeholders(en[key]) || "(none)"}`)
        continue
      }
      target.entries[key] = corrected
      changed++
      console.log(`${lang} ${key}: ${corrected}`)
    }
  }
  if (problems.length) {
    console.error(`\nNot applied:\n- ${problems.join("\n- ")}`)
  }
  save("om", targets.om.entries)
  save("am", targets.am.entries)
  console.log(`\n${changed} corrections applied.`)
  if (problems.length) process.exitCode = 1
}

const [command, file] = process.argv.slice(2)
if (command === "export") exportSheet(file ? resolve(file) : defaultSheet)
else if (command === "import" && file) importSheet(resolve(file))
else {
  console.error("Use: catalogue-translations.mjs export [file.csv] | import <file.csv>")
  process.exitCode = 1
}
