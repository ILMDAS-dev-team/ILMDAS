import { notFound } from "next/navigation"
import { EbookReader } from "@/components/EbookReader"

type ReadPageProps = { params: Promise<{ id: string }> }

export default async function CatalogueReadPage({ params }: ReadPageProps) {
  const { id } = await params
  if (!/^\d+$/.test(id)) notFound()
  return <EbookReader id={Number(id)} />
}
