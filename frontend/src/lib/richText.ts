/**
 * Small helpers for the descriptions authored with the rich-text editor.
 *
 * Staff write descriptions as a tiny subset of HTML. Values are sanitised before
 * they leave the page, so plain text and the allowed formatting are all that is
 * ever stored. The helpers avoid a DOM dependency where they can (the line
 * splitter is used while rendering on the server too).
 */

const ALLOWED_TAGS = new Set([
  "P",
  "DIV",
  "BR",
  "STRONG",
  "B",
  "EM",
  "I",
  "U",
  "S",
  "H1",
  "H2",
  "H3",
  "UL",
  "OL",
  "LI",
  "A",
  "BLOCKQUOTE",
])

/** Keep rich text to the small set of tags the editor produces. */
export function sanitizeRichText(html: string): string {
  if (typeof document === "undefined") return html
  const template = document.createElement("template")
  template.innerHTML = html
  const elements = Array.from(template.content.querySelectorAll("*"))
  for (const element of elements) {
    if (element.tagName === "SCRIPT" || element.tagName === "STYLE") {
      element.remove()
      continue
    }
    if (!ALLOWED_TAGS.has(element.tagName)) {
      element.replaceWith(...Array.from(element.childNodes))
      continue
    }
    for (const attribute of Array.from(element.attributes)) {
      const name = attribute.name.toLowerCase()
      const safeLink =
        element.tagName === "A" &&
        name === "href" &&
        /^(https?:|mailto:|\/|#)/i.test(attribute.value)
      const safeTarget =
        element.tagName === "A" && name === "target" && attribute.value === "_blank"
      const safeRel = element.tagName === "A" && name === "rel"
      if (!safeLink && !safeTarget && !safeRel) {
        element.removeAttribute(attribute.name)
      }
    }
    if (element.tagName === "A" && element.getAttribute("href")) {
      element.setAttribute("rel", "noopener noreferrer")
    }
  }
  return template.innerHTML
}

/** Sanitise a value and drop the surrounding markup when there is no text. */
export function cleanRichText(html: string): string {
  const safe = sanitizeRichText(html)
  if (typeof document === "undefined") return safe.trim()
  const probe = document.createElement("div")
  probe.innerHTML = safe
  return probe.textContent?.trim() ? safe : ""
}

function decodeEntities(value: string): string {
  if (typeof document !== "undefined") {
    const probe = document.createElement("textarea")
    probe.innerHTML = value
    return probe.value
  }
  return value
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
}

/**
 * Turn authored rich text into the lines a plain-text consumer expects. Used
 * for plan benefits, which are shown as a list of feature lines.
 */
export function richTextToLines(html: string): string[] {
  if (!html.includes("<")) {
    return html
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean)
  }

  const withBreaks = html
    .replace(/<\s*br\s*\/?\s*>/gi, "\n")
    .replace(/<\s*\/\s*(p|div|h[1-6]|li|blockquote|tr)\s*>/gi, "\n")
    .replace(/<\s*li[^>]*>/gi, "")
    .replace(/<[^>]+>/g, "")

  return decodeEntities(withBreaks)
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
}
