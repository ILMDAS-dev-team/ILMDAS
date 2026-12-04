import { ForgotPasswordForm } from "@/components/ForgotPasswordForm"

export const metadata = {
  title: "Reset your password",
}

export default function ForgotPasswordPage() {
  return (
    <div className="account-page">
      <ForgotPasswordForm />
    </div>
  )
}
