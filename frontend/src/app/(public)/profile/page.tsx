import { ProfileScreen } from "@/components/ProfileScreen"

export const metadata = {
  title: "Your profile",
}

export default function ProfilePage() {
  return (
    <div className="account-page">
      <ProfileScreen />
    </div>
  )
}
