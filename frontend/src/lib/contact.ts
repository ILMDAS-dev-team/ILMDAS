/**
 * Contact-data helpers for the ILMDAS frontend (ILMDAS-36).
 *
 * The backend is the authority on what a caller may see: it returns full contact
 * values to authorized roles and masked values (containing `*`) to everyone else.
 * The frontend only needs to tell a masked value apart from a missing one so it
 * can label it clearly; it never decides visibility itself.
 */

/**
 * True when a contact value has been masked by the backend (contains `*`).
 *
 * This is a best-effort display hint, not a trust signal: a real value could in
 * principle contain an asterisk, and the backend is the only authority on whether
 * a caller may see the full value. It is used solely to label masked output so a
 * reader does not mistake it for the real value.
 */
export function isMaskedContact(value: string | null | undefined): boolean {
  if (!value) return false
  return value.includes("*")
}

/** True when there is no contact value to show at all. */
export function isMissingContact(value: string | null | undefined): boolean {
  return value == null || value.trim() === ""
}
