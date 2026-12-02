"use client"

import Link from "next/link"
import { useCallback, useEffect, useState } from "react"
import { useAuth } from "@/context/AuthContext"
import { errorMessage } from "@/lib/apiErrors"
import { MEMBER_STATUS_LABELS } from "@/lib/members"
import { fetchMyProfile, type MyProfile, type ProfileLoan } from "@/lib/profile"

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString()
}

function LoanTable({
  loans,
  label,
  returned,
}: {
  loans: ProfileLoan[]
  label: string
  returned: boolean
}) {
  return (
    <table aria-label={label}>
      <thead>
        <tr>
          <th scope="col">Title</th>
          <th scope="col">Borrowed</th>
          <th scope="col">{returned ? "Returned" : "Due"}</th>
        </tr>
      </thead>
      <tbody>
        {loans.map((loan) => (
          <tr key={loan.id}>
            <td>{loan.title}</td>
            <td>{formatDate(loan.borrowed_at)}</td>
            <td>
              {returned && loan.returned_at
                ? formatDate(loan.returned_at)
                : formatDate(loan.due_at)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ProfileDetails({ profile }: { profile: MyProfile }) {
  const { account, member, subscription, loans } = profile
  const name = [account.first_name, account.last_name].filter(Boolean).join(" ") || account.username

  return (
    <>
      <h2>Account</h2>
      <dl>
        <dt>Name</dt>
        <dd>{name}</dd>
        <dt>Username</dt>
        <dd>{account.username}</dd>
        <dt>Email</dt>
        <dd>{account.email || "—"}</dd>
      </dl>

      <h2>Membership</h2>
      {member ? (
        <dl>
          <dt>Member number</dt>
          <dd>{member.member_number}</dd>
          <dt>Digital ID</dt>
          <dd>{member.digital_id}</dd>
          <dt>Category</dt>
          <dd>{member.category_name || member.category}</dd>
          <dt>Status</dt>
          <dd>{MEMBER_STATUS_LABELS[member.status]}</dd>
          <dt>Phone</dt>
          <dd>{member.phone || "—"}</dd>
          <dt>Current membership</dt>
          <dd>
            {subscription
              ? `${subscription.plan.name}, until ${formatDate(subscription.ends_at)}`
              : "None. Renew on the membership page."}
          </dd>
        </dl>
      ) : (
        <p>
          You are not a member yet. <Link href="/membership">Choose a membership plan</Link> to get
          a member number and borrow items.
        </p>
      )}
      <p>To correct your name or contact details, ask library staff.</p>

      <h2>Circulation</h2>
      <h3>Current loans</h3>
      {loans.active.length === 0 ? (
        <p>You have no items on loan.</p>
      ) : (
        <LoanTable loans={loans.active} label="Current loans" returned={false} />
      )}
      <h3>History</h3>
      {loans.history.length === 0 ? (
        <p>You have no past loans yet.</p>
      ) : (
        <LoanTable loans={loans.history} label="Loan history" returned />
      )}
    </>
  )
}

/** The signed-in member's own profile and circulation history (ILMDAS-35). */
export function MemberProfile() {
  const { user, loading: authLoading } = useAuth()
  const [profile, setProfile] = useState<MyProfile | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setError(null)
    try {
      setProfile(await fetchMyProfile())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load your profile."))
    }
  }, [])

  useEffect(() => {
    if (authLoading) return
    if (user) {
      void load()
    } else {
      setProfile(null)
    }
  }, [authLoading, user, load])

  return (
    <section className="simple-page">
      <h1>My profile</h1>

      {authLoading ? <p>Loading…</p> : null}

      {!authLoading && !user ? (
        <p>
          <Link href="/login?next=/account">Sign in</Link> to see your profile and loans.
        </p>
      ) : null}

      {user && error ? (
        <div role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => void load()}>
            Try again
          </button>
        </div>
      ) : null}

      {user && !profile && !error ? <p>Loading your profile…</p> : null}

      {user && profile ? <ProfileDetails profile={profile} /> : null}
    </section>
  )
}
