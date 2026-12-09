import { readFileSync } from "fs"
import { join } from "path"

function read(relativePath: string) {
  return readFileSync(join(process.cwd(), relativePath), "utf8")
}

test("public shell has no administration or staff links", () => {
  const layout = read("src/app/(public)/layout.tsx")
  expect(layout.includes("Administration")).toBe(false)
  expect(layout.includes("/staff")).toBe(false)
  expect(layout.includes("IIIF status")).toBe(false)
  expect(layout.includes("Home")).toBe(true)
  // E-books live under the Catalogue item (its Books tab); /opac redirects there.
  expect(layout.includes("E-Book")).toBe(false)
  expect(layout.includes("/opac")).toBe(false)
  expect(layout.includes("Catalogue")).toBe(true)
})

test("staff shell reserves the module places", () => {
  const layout = read("src/app/(staff)/staff/layout.tsx")
  for (const label of [
    "Dashboard",
    "Catalogue",
    "Circulation",
    "Membership",
    "Archive",
    "Publishing",
    "Reports",
    "Administration",
  ]) {
    expect(layout.includes(label)).toBe(true)
  }
  // The workspace entry point is the dashboard, not a generic Home link.
  expect(layout.includes('label: "Home"')).toBe(false)
  expect(layout.includes("StaffIcon")).toBe(true)
  // Staff-only screens do not offer the public visitor language picker.
  expect(layout.includes("LanguageSlot")).toBe(false)
})

test("staff layout sends visitors without a staff session to login", () => {
  const layout = read("src/app/(staff)/staff/layout.tsx")
  expect(layout.includes("useAuth()")).toBe(true)
  expect(layout.includes("isStaff(user)")).toBe(true)
  // Signed in without a staff role: denied in place, not sent back to login (no loop)
  expect(layout.includes("<AccessDenied />")).toBe(true)
  // Admin-only links: Administration, the audit log, staff registration (ILMDAS-551)
  // and member categories and statuses (ILMDAS-33)
  const adminOnly = layout.slice(
    layout.indexOf("const ADMIN_ONLY_LINKS"),
    layout.indexOf("])", layout.indexOf("const ADMIN_ONLY_LINKS"))
  )
  for (const href of [
    "/staff/administration",
    "/staff/audit",
    "/staff/accounts",
    "/staff/membership/reference-data",
  ]) {
    expect(adminOnly.includes(`"${href}"`)).toBe(true)
  }
  expect(layout.includes("if (!user) {")).toBe(true)
  expect(layout.includes('redirect("/login?next=/staff")')).toBe(true)
})

test("staff shell offers catalogue managers one create e-book shortcut", () => {
  const layout = read("src/app/(staff)/staff/layout.tsx")
  expect(layout.includes("Create e-book")).toBe(true)
  expect(layout.includes("ROLE_LIBRARIAN")).toBe(true)
  expect(layout.includes("ROLE_DIGITAL_ARCHIVIST")).toBe(true)
  expect(layout.includes("ROLE_SYSTEM_ADMINISTRATOR")).toBe(true)
  expect(layout.includes("hasAnyRole(user, EBOOK_CREATOR_ROLES)")).toBe(true)
})

test("shells fit a 360px viewport and a desktop width", () => {
  const css = read("src/app/globals.css")
  expect(css.includes("width: 100%")).toBe(true)
  expect(css.includes("box-sizing: border-box")).toBe(true)
  expect(css.includes("@media (max-width: 360px)")).toBe(true)
  expect(css.includes(".public-site")).toBe(true)
  expect(css.includes("--home-teal")).toBe(true)
  expect(css.includes("--home-green-deep")).toBe(true)
  const publicLayout = read("src/app/(public)/layout.tsx")
  const staffLayout = read("src/app/(staff)/staff/layout.tsx")
  expect(publicLayout.includes('className="shell"')).toBe(true)
  expect(staffLayout.includes('className="shell staff-app"')).toBe(true)
})
