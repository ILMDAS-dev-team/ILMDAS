import { isMaskedContact, isMissingContact } from "@/lib/contact"

/**
 * Render a member contact value (ILMDAS-36).
 *
 * A full value is shown as-is, a masked value is shown with a clear "masked" badge
 * so it is never mistaken for the real value, and a missing value is labelled so it
 * is never mistaken for a masked one. The backend decides which case applies.
 */
export function MaskedContact({ value }: { value: string | null | undefined }) {
  if (isMissingContact(value)) {
    return <span className="contact contact--missing">Not provided</span>
  }
  const masked = isMaskedContact(value)
  return (
    <span className={masked ? "contact contact--masked" : "contact"}>
      {value}
      {masked ? <span className="contact__badge"> (masked)</span> : null}
    </span>
  )
}
