/**
 * Online payment (ILMDAS-63). The amount always comes from the server; the browser only
 * names what is being paid for. Card details are entered on the provider's page, never here.
 */

import { sendJson } from "@/lib/apiErrors"

export type PaymentService = "membership_request"

export type MemberPayment = {
  local_reference: string
  purpose: PaymentService | "fine"
  purpose_id: number
  amount: string
  currency: string
  status: "pending" | "succeeded" | "failed" | "cancelled"
  provider: string
  provider_label: string
  /** The provider's hosted checkout page. */
  checkout_url: string
  created_at: string
}

/** Start (or resume) a payment. A disabled service answers with a "pay at the library" message. */
export function startPayment(service: PaymentService, id: number): Promise<MemberPayment> {
  return sendJson("/api/v1/payments/", { service, id }, "Online payment could not be started.")
}
