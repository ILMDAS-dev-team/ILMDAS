"use client"

import Link from "next/link"
import { useAuth } from "@/context/AuthContext"
import { ChangePasswordForm } from "@/components/ChangePasswordForm"

// Figma: "Profile page" — public layout, shows account details and password change.
export function ProfileScreen() {
  const { user, loading, isSystemAdministrator, isStaff } = useAuth()

  if (loading) {
    return (
      <section className="account-panel">
        <h1>Your profile</h1>
        <p className="account-note" role="status">
          Loading your profile…
        </p>
      </section>
    )
  }

  if (!user) {
    return (
      <section className="account-panel">
        <h1>Your profile</h1>
        <p className="account-note">
          Please sign in to view your account and change your password.
        </p>
        <p className="account-link-button">
          <Link className="link-button" href="/login?next=/profile">
            Sign in
          </Link>
        </p>
      </section>
    )
  }

  return (
    <section className="account-panel account-panel--wide">
      <h1>Your profile</h1>

      <dl className="account-meta">
        <div>
          <dt>Username</dt>
          <dd>{user.username}</dd>
        </div>
        <div>
          <dt>Email</dt>
          <dd>{user.email}</dd>
        </div>
        <div>
          <dt>Roles</dt>
          <dd>{user.roles.map((r) => r.name).join(", ") || "Member"}</dd>
        </div>
        <div>
          <dt>System administrator</dt>
          <dd>{isSystemAdministrator() ? "Yes" : "No"}</dd>
        </div>
        <div>
          <dt>Library staff</dt>
          <dd>{isStaff() ? "Yes" : "No"}</dd>
        </div>
      </dl>

      <ChangePasswordForm />
    </section>
  )
}
