import { notFound } from "next/navigation"
import { ItemDetail } from "@/components/ItemDetail"

type ItemPageProps = { params: Promise<{ id: string }> }

export default async function CatalogueItemPage({ params }: ItemPageProps) {
  const { id } = await params
  if (!/^\d+$/.test(id)) notFound()
  return <ItemDetail id={Number(id)} />
}
