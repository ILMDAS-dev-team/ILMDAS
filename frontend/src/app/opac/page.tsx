import { redirect } from "next/navigation"

type OpacPageProps = {
  searchParams: Promise<Record<string, string | string[] | undefined>>
}

/** Old E-Book links now open the Books tab of the catalogue, keeping the query. */
export default async function OpacPage({ searchParams }: OpacPageProps) {
  const params = await searchParams
  const query = new URLSearchParams({ format: "books" })
  for (const [key, value] of Object.entries(params)) {
    if (key === "format") continue
    if (Array.isArray(value)) {
      value.forEach((item) => query.append(key, item))
    } else if (typeof value === "string") {
      query.append(key, value)
    }
  }
  redirect(`/catalogue?${query.toString()}`)
}
