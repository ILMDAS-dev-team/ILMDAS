import { ResetPasswordForm } from "@/components/ResetPasswordForm"

export const metadata = {
  title: "Choose a new password",
}

type ResetPasswordPageProps = {
  searchParams: Promise<{ uid?: string | string[]; token?: string | string[] }>
}

export default async function ResetPasswordPage({ searchParams }: ResetPasswordPageProps) {
  const { uid, token } = await searchParams
  return (
    <div className="account-page">
      <ResetPasswordForm
        uid={Array.isArray(uid) ? uid[0] : uid}
        token={Array.isArray(token) ? token[0] : token}
      />
    </div>
  )
}
