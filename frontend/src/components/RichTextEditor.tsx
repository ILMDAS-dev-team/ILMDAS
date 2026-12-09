"use client"

/**
 * A small rich-text editor for staff-authored descriptions.
 *
 * It deliberately produces a tiny subset of HTML (bold, italic, underline,
 * headings, lists and links) so the value can be sanitised before it is saved.
 * The editor is shared by the member categories and membership plan forms.
 */

import { useEffect, useId, useRef, useState, type ReactNode } from "react"
import styles from "./RichTextEditor.module.css"

function LinkIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
      <path
        d="M8.2 11.8 11.8 8.2M7 12.9l-1 1a2.4 2.4 0 0 1-3.4-3.4l2.6-2.6a2.4 2.4 0 0 1 3.4 0M13 7.1l1-1a2.4 2.4 0 0 1 3.4 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0"
        strokeLinecap="round"
      />
    </svg>
  )
}

function ListIcon({ ordered = false }: { ordered?: boolean }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d="M8 5h9M8 10h9M8 15h9" strokeLinecap="round" />
      {ordered ? (
        <text x="2" y="6.5" fontSize="4" fill="currentColor" stroke="none">
          1
        </text>
      ) : (
        <circle cx="4" cy="5" r="1" fill="currentColor" stroke="none" />
      )}
      {ordered ? (
        <text x="2" y="11.8" fontSize="4" fill="currentColor" stroke="none">
          2
        </text>
      ) : (
        <circle cx="4" cy="10" r="1" fill="currentColor" stroke="none" />
      )}
      {ordered ? (
        <text x="2" y="17" fontSize="4" fill="currentColor" stroke="none">
          3
        </text>
      ) : (
        <circle cx="4" cy="15" r="1" fill="currentColor" stroke="none" />
      )}
    </svg>
  )
}

function ClearIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
      <path d="M4 15h12" strokeLinecap="round" />
      <path d="m5 11 6-6 4 4-6 6H5v-4z" strokeLinejoin="round" />
    </svg>
  )
}

/** Show legacy plain-text descriptions with their line breaks intact. */
function toEditorHtml(value: string): string {
  if (!value || value.includes("<")) return value
  const probe = document.createElement("div")
  probe.textContent = value
  return probe.innerHTML.replace(/\r?\n/g, "<br>")
}

export type RichTextEditorProps = {
  value: string
  onChange: (html: string) => void
  disabled?: boolean
  /** Names the editor for assistive technology and the formatting toolbar. */
  label?: string
  placeholder?: string
}

export function RichTextEditor({
  value,
  onChange,
  disabled = false,
  label = "Description",
  placeholder,
}: RichTextEditorProps) {
  const editorRef = useRef<HTMLDivElement>(null)
  const linkInputId = useId()
  const [linkOpen, setLinkOpen] = useState(false)
  const [linkUrl, setLinkUrl] = useState("")

  useEffect(() => {
    const editor = editorRef.current
    if (!editor) return
    const next = toEditorHtml(value)
    if (editor.innerHTML !== next) editor.innerHTML = next
  }, [value])

  function emit() {
    onChange(editorRef.current?.innerHTML ?? "")
  }

  function run(command: string, argument?: string) {
    if (disabled) return
    editorRef.current?.focus()
    if (typeof document.execCommand === "function") {
      document.execCommand(command, false, argument)
    }
    emit()
  }

  function applyLink() {
    const url = linkUrl.trim()
    if (!url) return
    const normalized = /^(https?:|mailto:|\/|#)/i.test(url) ? url : `https://${url}`
    run("createLink", normalized)
    setLinkOpen(false)
    setLinkUrl("")
  }

  function tool(toolLabel: string, command: string, argument?: string, content?: ReactNode) {
    return (
      <button
        type="button"
        className={styles.toolButton}
        aria-label={toolLabel}
        title={toolLabel}
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => run(command, argument)}
        disabled={disabled}
      >
        {content ?? toolLabel}
      </button>
    )
  }

  return (
    <div className={styles.editor}>
      <div className={styles.editorToolbar} role="toolbar" aria-label={`${label} formatting`}>
        {tool("Bold", "bold", undefined, <strong>B</strong>)}
        {tool("Italic", "italic", undefined, <em>I</em>)}
        {tool(
          "Underline",
          "underline",
          undefined,
          <span style={{ textDecoration: "underline" }}>U</span>
        )}
        <span className={styles.toolbarDivider} aria-hidden="true" />
        {tool("Heading 1", "formatBlock", "h1", "H1")}
        {tool("Heading 2", "formatBlock", "h2", "H2")}
        {tool("Paragraph", "formatBlock", "p", "¶")}
        <span className={styles.toolbarDivider} aria-hidden="true" />
        {tool("Bulleted list", "insertUnorderedList", undefined, <ListIcon />)}
        {tool("Numbered list", "insertOrderedList", undefined, <ListIcon ordered />)}
        <button
          type="button"
          className={styles.toolButton}
          aria-label="Insert link"
          title="Insert link"
          aria-expanded={linkOpen}
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => setLinkOpen((open) => !open)}
          disabled={disabled}
        >
          <LinkIcon />
        </button>
        {tool("Clear formatting", "removeFormat", undefined, <ClearIcon />)}
      </div>

      {linkOpen ? (
        <div className={styles.linkBar}>
          <label htmlFor={linkInputId} className={styles.linkBarLabel}>
            Link URL
          </label>
          <input
            id={linkInputId}
            type="url"
            value={linkUrl}
            onChange={(event) => setLinkUrl(event.target.value)}
            placeholder="https://example.org"
            disabled={disabled}
          />
          <button
            type="button"
            className={styles.linkPrimary}
            onClick={applyLink}
            disabled={disabled || !linkUrl.trim()}
          >
            Insert
          </button>
          <button
            type="button"
            className={styles.linkSecondary}
            onClick={() => {
              setLinkOpen(false)
              setLinkUrl("")
            }}
            disabled={disabled}
          >
            Cancel
          </button>
        </div>
      ) : null}

      <div
        ref={editorRef}
        className={styles.editorSurface}
        contentEditable={!disabled}
        suppressContentEditableWarning
        role="textbox"
        aria-multiline="true"
        aria-label={label}
        aria-disabled={disabled || undefined}
        data-placeholder={placeholder ?? `Write ${label.toLowerCase()}…`}
        onInput={emit}
      />
    </div>
  )
}

export default RichTextEditor
