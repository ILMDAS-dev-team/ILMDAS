import type { Metadata } from "next"
import { MembershipPlanSelection } from "@/components/MembershipPlanSelection"

export const metadata: Metadata = {
  title: "Membership Plans | ILMDAS",
  description: "Compare ILMDAS membership plans and choose the right subscription for you.",
}

export default function PlansPage() {
  return <MembershipPlanSelection />
}
