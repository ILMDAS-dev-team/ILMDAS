/**
 * Contact-data helpers for the ILMDAS frontend (ILMDAS-36).
 *
 * The backend is the authority on what a caller may see: it returns full contact
 * values to authorized roles and masked values (containing `*`) to everyone else.
 * The frontend only needs to tell a masked value apart from a missing one so it
 * can label it clearly; it never decides visibility itself.
 */

/** True when a contact value has been masked by the backend (contains `*`). */
export function isMaskedContact(value: string | null | undefined): boolean {
  if (!value) return false
  return value.includes("*")
}

/** True when there is no contact value to show at all. */
export function isMissingContact(value: string | null | undefined): boolean {
  return value == null || value.trim() === ""
}
