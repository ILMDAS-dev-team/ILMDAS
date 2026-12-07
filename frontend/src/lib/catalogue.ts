/**
 * Catalogue resource API (ILMDAS-37; FR-CAT-001..003, UC-01).
 *
 * Catalogue fields will be customised later; e-books are the current focus.
 * Authorized library and archive staff create, view and edit records. The server
 * assigns the stable identifier; clients never send it, so an edit keeps the same one.
 */

import { sendJson } from "./apiErrors"

export type ResourceType =
  | "ebook"
  | "book"
  | "audiobook"
  | "journal"
  | "article"
  | "thesis"
  | "report"
  | "manuscript"
  | "map"
  | "audiovisual"
  | "digital_object"
  | "other"

export const RESOURCE_TYPE_LABELS: Record<ResourceType, string> = {
  ebook: "E-book",
  book: "Book",
  audiobook: "Audiobook",
  journal: "Journal",
  article: "Article",
  thesis: "Thesis",
  report: "Report",
  manuscript: "Manuscript",
  map: "Map",
  audiovisual: "Audiovisual",
  digital_object: "Digital object",
  other: "Other",
}

export const RESOURCE_TYPES = Object.keys(RESOURCE_TYPE_LABELS) as ResourceType[]

export type AccessLevel = "public" | "member" | "staff" | "restricted"

export const ACCESS_LEVEL_LABELS: Record<AccessLevel, string> = {
  public: "Public",
  member: "Members only",
  staff: "Staff only",
  restricted: "Restricted",
}

export const ACCESS_LEVELS = Object.keys(ACCESS_LEVEL_LABELS) as AccessLevel[]

export type ResourceStatus = "draft" | "published" | "archived"

export type IndexStatus = "not_indexed" | "indexed" | "failed"

export type CatalogueOption = {
  value: string
  label: string
}

export type CatalogueMetadata = {
  resource_types: CatalogueOption[]
  access_levels: CatalogueOption[]
  languages: CatalogueOption[]
  ownerships: CatalogueOption[]
  categories: CatalogueOption[]
  statuses: CatalogueOption[]
}

function options(labels: Record<string, string>): CatalogueOption[] {
  return Object.entries(labels).map(([value, label]) => ({ value, label }))
}

export const DEFAULT_METADATA: CatalogueMetadata = {
  resource_types: options(RESOURCE_TYPE_LABELS),
  access_levels: options(ACCESS_LEVEL_LABELS),
  languages: [
    { value: "om", label: "Afaan Oromoo" },
    { value: "en", label: "English" },
    { value: "am", label: "Amharic" },
  ],
  ownerships: [
    { value: "library", label: "Library owned" },
    { value: "external", label: "External" },
  ],
  categories: [
    { value: "computer_science", label: "Computer science" },
    { value: "history", label: "History" },
    { value: "literature", label: "Literature" },
    { value: "science", label: "Science" },
    { value: "social_sciences", label: "Social sciences" },
    { value: "reference", label: "Reference" },
    { value: "other", label: "Other" },
  ],
  statuses: [
    { value: "draft", label: "Draft" },
    { value: "published", label: "Published" },
    { value: "archived", label: "Archived" },
  ],
}

/** Extended bibliographic record for full catalogue management */
export type BibliographicRecord = {
  id: number
  identifier: string
  /** Basic bibliographic information */
  title: string
  subtitle?: string
  author: string
  additional_contributors?: string
  resource_type: ResourceType
  resource_type_label: string
  edition?: string
  publication_year: string
  publisher?: string
  place_of_publication?: string
  isbn_issn?: string
  language: string
  language_label: string
  /** Physical description */
  number_of_pages?: string
  physical_format?: string
  dimensions?: string
  illustrations?: string
  accompanying_materials?: string
  /** Classification */
  ddc_classification?: string
  ddc_description?: string
  /** Additional information */
  abstract_description?: string
  notes?: string
  keywords?: string
  /** Record management */
  access_level: AccessLevel
  access_level_label: string
  status: ResourceStatus
  status_label: string
  published_at: string | null
  created_by: number | null
  created_by_name: string | null
  created_at: string
  updated_at: string
  /** Legacy fields for ResourceRegistry compatibility */
  creator: string
  publication_date: string
  ownership: "library" | "external"
  ownership_label: string
  category:
    | "computer_science"
    | "history"
    | "literature"
    | "science"
    | "social_sciences"
    | "reference"
    | "other"
  category_label: string
}

/** Input type for creating/updating records (matches API expectations) */
export type RecordInput = {
  title: string
  subtitle?: string
  author: string
  additional_contributors?: string
  resource_type: ResourceType
  edition?: string
  publication_year: string
  publisher?: string
  place_of_publication?: string
  isbn_issn?: string
  language: string
  number_of_pages?: string
  physical_format?: string
  dimensions?: string
  illustrations?: string
  accompanying_materials?: string
  ddc_classification?: string
  ddc_description?: string
  abstract_description?: string
  notes?: string
  keywords?: string
  access_level: AccessLevel
  status: ResourceStatus
}

/** Search and filter parameters */
export type CatalogueFilters = {
  // Legacy types for backwards compatibility with ResourceRegistry
  /** @deprecated Use BibliographicRecord instead */
  search?: string
  resource_type?: ResourceType
  publication_year?: string
  status?: ResourceStatus
  sort_by?:
    "title" | "author" | "publication_year" | "ddc_classification" | "created_at" | "updated_at"
  sort_order?: "asc" | "desc"
  page?: number
  page_size?: number
}

/** Paginated response */
export type PaginatedRecords = {
  records: BibliographicRecord[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

/** @deprecated Legacy type for backwards compatibility with ResourceRegistry (e-book management). */
export type Resource = {
  id: number
  identifier: string
  title: string
  creator: string
  resource_type: ResourceType
  resource_type_label: string
  publication_date: string
  language: string
  language_label: string
  ownership: string
  ownership_label: string
  category: string
  category_label: string
  access_level: AccessLevel
  access_level_label: string
  status: ResourceStatus
  status_label: string
  published_at: string | null
  index_status: IndexStatus
  index_status_label: string
  index_error: string
  indexed_at: string | null
  last_index_attempt_at: string | null
  created_by: number | null
  created_by_name: string | null
  updated_by: number | null
  updated_by_name: string | null
  created_at: string
  updated_at: string
}

/** @deprecated Legacy input type for backwards compatibility with ResourceRegistry (e-book management). */
export type ResourceInput = {
  title: string
  creator: string
  resource_type: ResourceType
  publication_date: string
  language: string
  ownership: string
  category: string
  access_level: AccessLevel
}

/** Mock data storage key */
export const MOCK_STORAGE_KEY = "ilmdas_catalogue_mock_data"

/** Generate a unique identifier */
export function generateIdentifier(): string {
  const timestamp = Date.now().toString(36)
  const random = Math.random().toString(36).substring(2, 8)
  return `CAT-${timestamp}-${random}`.toUpperCase()
}

/** Initialize mock data in localStorage */
export function initializeMockData(): BibliographicRecord[] {
  if (typeof window === "undefined") return getDefaultMockData()

  const stored = localStorage.getItem(MOCK_STORAGE_KEY)
  if (stored) {
    try {
      return JSON.parse(stored)
    } catch {
      return getDefaultMockData()
    }
  }

  const data = getDefaultMockData()
  localStorage.setItem(MOCK_STORAGE_KEY, JSON.stringify(data))
  return data
}

/** Get default mock data */
export function getDefaultMockData(): BibliographicRecord[] {
  const baseRecords: BibliographicRecord[] = [
    {
      id: 1,
      identifier: "CAT-001",
      title: "The History of Oromo People",
      subtitle: "From Ancient Times to the Present",
      author: "Mohammed Hassen",
      additional_contributors: "Edited by Gemetchu Megerssa",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "2nd",
      publication_year: "2022",
      publisher: "Red Sea Press",
      place_of_publication: "Trenton, NJ",
      isbn_issn: "978-1569025814",
      language: "en",
      language_label: "English",
      number_of_pages: "456",
      physical_format: "Hardcover",
      dimensions: "23 x 15 cm",
      illustrations: "Maps, photographs",
      accompanying_materials: "Bibliography, index",
      ddc_classification: "963.04",
      ddc_description: "History of Northeast Africa - Ethiopia",
      abstract_description:
        "A comprehensive history of the Oromo people from their origins to the present day, covering their culture, politics, and struggle for recognition.",
      notes: "Standard reference work on Oromo history",
      keywords: "Oromo, Ethiopia, history, Africa",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2023-01-15T10:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2023-01-10T09:00:00Z",
      updated_at: "2023-01-15T10:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Mohammed Hassen",
      publication_date: "2022",
      ownership: "library",
      ownership_label: "Library owned",
      category: "history",
      category_label: "History",
    },
    {
      id: 2,
      identifier: "CAT-002",
      title: "Afaan Oromoo: A Linguistic Introduction",
      subtitle: "Grammar, Syntax, and Vocabulary",
      author: "Tilahun Gamta",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "1st",
      publication_year: "2019",
      publisher: "Addis Ababa University Press",
      place_of_publication: "Addis Ababa",
      isbn_issn: "978-9994456123",
      language: "om",
      language_label: "Afaan Oromoo",
      number_of_pages: "312",
      physical_format: "Paperback",
      dimensions: "21 x 14 cm",
      illustrations: "Tables, diagrams",
      ddc_classification: "496.3",
      ddc_description: "Afro-Asiatic languages - Cushitic - Oromo",
      abstract_description:
        "An introductory textbook on the Oromo language covering phonology, morphology, syntax, and basic vocabulary with exercises.",
      keywords: "Oromo language, linguistics, grammar, Afaan Oromoo",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2019-09-01T08:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2019-08-15T09:00:00Z",
      updated_at: "2019-09-01T08:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Tilahun Gamta",
      publication_date: "2019",
      ownership: "library",
      ownership_label: "Library owned",
      category: "reference",
      category_label: "Reference",
    },
    {
      id: 3,
      identifier: "CAT-003",
      title: "Digital Preservation of Cultural Heritage",
      author: "Abebe Kebede",
      resource_type: "ebook",
      resource_type_label: "E-book",
      edition: "1st",
      publication_year: "2023",
      publisher: "UNESCO Publishing",
      place_of_publication: "Paris",
      isbn_issn: "978-9231005678",
      language: "en",
      language_label: "English",
      number_of_pages: "180",
      physical_format: "PDF",
      dimensions: "A4",
      illustrations: "Figures, screenshots",
      accompanying_materials: "Appendix with tool comparisons",
      ddc_classification: "025.84",
      ddc_description: "Digital preservation - Library and information sciences",
      abstract_description:
        "Guidelines and best practices for digitizing and preserving cultural heritage materials, with case studies from African institutions.",
      notes: "Open access publication",
      keywords: "digital preservation, cultural heritage, digitization, Africa",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2023-06-20T12:00:00Z",
      created_by: 2,
      created_by_name: "Digital Archivist",
      created_at: "2023-06-01T10:00:00Z",
      updated_at: "2023-06-20T12:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Abebe Kebede",
      publication_date: "2023",
      ownership: "library",
      ownership_label: "Library owned",
      category: "reference",
      category_label: "Reference",
    },
    {
      id: 4,
      identifier: "CAT-004",
      title: "Journal of Ethiopian Studies",
      subtitle: "Volume 45, Issue 2",
      author: "Institute of Ethiopian Studies",
      resource_type: "journal",
      resource_type_label: "Journal",
      publication_year: "2023",
      publisher: "Addis Ababa University",
      place_of_publication: "Addis Ababa",
      isbn_issn: "ISSN 0256-7890",
      language: "en",
      language_label: "English",
      number_of_pages: "240",
      physical_format: "Print",
      dimensions: "27 x 21 cm",
      illustrations: "Photographs, maps, charts",
      ddc_classification: "963.05",
      ddc_description: "Periodicals on Ethiopian studies",
      abstract_description:
        "Peer-reviewed journal featuring research articles on Ethiopian history, culture, languages, and contemporary issues.",
      keywords: "Ethiopian studies, journal, history, culture",
      access_level: "member",
      access_level_label: "Members only",
      status: "published",
      status_label: "Published",
      published_at: "2023-12-01T00:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2023-11-15T09:00:00Z",
      updated_at: "2023-12-01T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Institute of Ethiopian Studies",
      publication_date: "2023",
      ownership: "library",
      ownership_label: "Library owned",
      category: "reference",
      category_label: "Reference",
    },
    {
      id: 5,
      identifier: "CAT-005",
      title: "Oromo Oral Literature: Poems and Songs",
      author: "Gemetchu Megerssa",
      additional_contributors: "Translated by Various Scholars",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "1st",
      publication_year: "2021",
      publisher: "Oromo Cultural Center",
      place_of_publication: "Finfinne",
      isbn_issn: "978-9994456789",
      language: "om",
      language_label: "Afaan Oromoo",
      number_of_pages: "380",
      physical_format: "Paperback",
      dimensions: "22 x 15 cm",
      illustrations: "None",
      ddc_classification: "896.3",
      ddc_description: "Afro-Asiatic literature - Oromo literature",
      abstract_description:
        "A collection of traditional Oromo poems, songs, and oral narratives with translations and cultural commentary.",
      notes: "Bilingual edition (Oromo/English)",
      keywords: "Oromo literature, oral tradition, poetry, songs, folklore",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2021-03-10T10:00:00Z",
      created_by: 3,
      created_by_name: "Curator",
      created_at: "2021-02-01T09:00:00Z",
      updated_at: "2021-03-10T10:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Gemetchu Megerssa",
      publication_date: "2021",
      ownership: "library",
      ownership_label: "Library owned",
      category: "literature",
      category_label: "Literature",
    },
    {
      id: 6,
      identifier: "CAT-006",
      title: "Climate Change Adaptation in the Horn of Africa",
      author: "Fekadu Beyene",
      additional_contributors: "Contributions by IPCC Working Group II",
      resource_type: "report",
      resource_type_label: "Report",
      edition: "1st",
      publication_year: "2022",
      publisher: "UNDP",
      place_of_publication: "Nairobi",
      isbn_issn: "978-9211264532",
      language: "en",
      language_label: "English",
      number_of_pages: "156",
      physical_format: "Paperback",
      dimensions: "29 x 21 cm",
      illustrations: "Maps, charts, tables",
      ddc_classification: "363.73874",
      ddc_description: "Climate change mitigation - Africa, East",
      abstract_description:
        "Assessment of climate change impacts and adaptation strategies for vulnerable communities in the Horn of Africa region.",
      keywords: "climate change, adaptation, Horn of Africa, environmental policy",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2022-11-15T09:00:00Z",
      created_by: 2,
      created_by_name: "Digital Archivist",
      created_at: "2022-10-01T09:00:00Z",
      updated_at: "2022-11-15T09:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Fekadu Beyene",
      publication_date: "2022",
      ownership: "external",
      ownership_label: "External",
      category: "science",
      category_label: "Science",
    },
    {
      id: 7,
      identifier: "CAT-007",
      title: "Traditional Medicine in Oromo Society",
      author: "Dereje Feyissa",
      resource_type: "thesis",
      resource_type_label: "Thesis",
      edition: "1st",
      publication_year: "2020",
      publisher: "Addis Ababa University",
      place_of_publication: "Addis Ababa",
      isbn_issn: "978-9994456345",
      language: "en",
      language_label: "English",
      number_of_pages: "298",
      physical_format: "Paperback",
      dimensions: "21 x 15 cm",
      illustrations: "Photographs, diagrams",
      ddc_classification: "615.321",
      ddc_description: "Alternative medicine - Ethnopharmacology",
      abstract_description:
        "A doctoral thesis examining traditional healing practices among the Oromo, including herbal medicine, bone setting, and spiritual healing.",
      notes: "PhD thesis in Medical Anthropology",
      keywords: "traditional medicine, Oromo, ethnopharmacology, medical anthropology",
      access_level: "member",
      access_level_label: "Members only",
      status: "published",
      status_label: "Published",
      published_at: "2020-07-01T00:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2020-06-01T09:00:00Z",
      updated_at: "2020-07-01T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Dereje Feyissa",
      publication_date: "2020",
      ownership: "library",
      ownership_label: "Library owned",
      category: "science",
      category_label: "Science",
    },
    {
      id: 8,
      identifier: "CAT-008",
      title: "Atlas of the Oromo Region",
      author: "Ethiopian Mapping Authority",
      resource_type: "map",
      resource_type_label: "Map",
      edition: "3rd",
      publication_year: "2021",
      publisher: "Ethiopian Mapping Authority",
      place_of_publication: "Addis Ababa",
      isbn_issn: "978-9994456901",
      language: "en",
      language_label: "English",
      number_of_pages: "120",
      physical_format: "Hardcover atlas",
      dimensions: "35 x 27 cm",
      illustrations: "Full-color maps, satellite imagery",
      ddc_classification: "912.63",
      ddc_description: "Atlases - Ethiopia - Oromo region",
      abstract_description:
        "Comprehensive atlas of the Oromia region showing administrative boundaries, physical geography, population distribution, and infrastructure.",
      keywords: "atlas, Oromia, maps, geography, Ethiopia",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2021-05-20T08:00:00Z",
      created_by: 2,
      created_by_name: "Digital Archivist",
      created_at: "2021-04-15T09:00:00Z",
      updated_at: "2021-05-20T08:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Ethiopian Mapping Authority",
      publication_date: "2021",
      ownership: "library",
      ownership_label: "Library owned",
      category: "reference",
      category_label: "Reference",
    },
    {
      id: 9,
      identifier: "CAT-009",
      title: "Irreechaa: The Oromo Thanksgiving Festival",
      subtitle: "Documentary Film",
      author: "Tadesse Kersmo",
      additional_contributors: "Produced by Oromia Media Network",
      resource_type: "audiovisual",
      resource_type_label: "Audiovisual",
      edition: "1st",
      publication_year: "2022",
      publisher: "Oromia Broadcasting Network",
      place_of_publication: "Finfinne",
      isbn_issn: "",
      language: "om",
      language_label: "Afaan Oromoo",
      number_of_pages: "",
      physical_format: "MP4 video",
      dimensions: "1920x1080, 45 min",
      illustrations: "",
      accompanying_materials: "Subtitle file (English)",
      ddc_classification: "394.26963",
      ddc_description: "Customs and festivals - Ethiopia - Oromo",
      abstract_description:
        "A documentary film exploring the cultural significance of Irreechaa, the annual Oromo thanksgiving festival celebrated at Lake Hora.",
      notes: "Available with English subtitles",
      keywords: "Irreechaa, Oromo culture, festival, documentary, cultural heritage",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2022-10-01T10:00:00Z",
      created_by: 3,
      created_by_name: "Curator",
      created_at: "2022-09-01T09:00:00Z",
      updated_at: "2022-10-01T10:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Tadesse Kersmo",
      publication_date: "2022",
      ownership: "library",
      ownership_label: "Library owned",
      category: "other",
      category_label: "Other",
    },
    {
      id: 10,
      identifier: "CAT-010",
      title: "Machine Learning for African Languages",
      author: "Asmelash Teka Hadgu",
      resource_type: "article",
      resource_type_label: "Article",
      edition: "",
      publication_year: "2023",
      publisher: "ACM Digital Library",
      place_of_publication: "New York",
      isbn_issn: "DOI: 10.1145/3544548",
      language: "en",
      language_label: "English",
      number_of_pages: "12",
      physical_format: "PDF",
      dimensions: "A4",
      illustrations: "Figures, tables",
      ddc_classification: "006.35",
      ddc_description: "Natural language processing - African languages",
      abstract_description:
        "A survey of machine learning approaches for low-resource African languages, with focus on Afaan Oromoo, Amharic, and Tigrinya.",
      notes: "Conference paper from ACL 2023",
      keywords: "machine learning, NLP, African languages, low-resource languages, Afaan Oromoo",
      access_level: "staff",
      access_level_label: "Staff only",
      status: "published",
      status_label: "Published",
      published_at: "2023-07-15T00:00:00Z",
      created_by: 2,
      created_by_name: "Digital Archivist",
      created_at: "2023-06-01T09:00:00Z",
      updated_at: "2023-07-15T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Asmelash Teka Hadgu",
      publication_date: "2023",
      ownership: "external",
      ownership_label: "External",
      category: "computer_science",
      category_label: "Computer science",
    },
    {
      id: 11,
      identifier: "CAT-011",
      title: "Gadaa System: Indigenous Democracy in Africa",
      author: "Asmarom Legesse",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "2nd",
      publication_year: "2016",
      publisher: "Red Sea Press",
      place_of_publication: "Trenton, NJ",
      isbn_issn: "978-1569025678",
      language: "en",
      language_label: "English",
      number_of_pages: "344",
      physical_format: "Paperback",
      dimensions: "23 x 15 cm",
      illustrations: "Diagrams, genealogical charts",
      ddc_classification: "320.963",
      ddc_description: "Political science - Africa - Indigenous political systems",
      abstract_description:
        "A classic study of the Gadaa system, the traditional democratic governance system of the Oromo people, with analysis of its structure and contemporary relevance.",
      notes: "Reprint with new introduction",
      keywords: "Gadaa, Oromo democracy, indigenous governance, political anthropology",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2016-04-01T00:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2016-03-01T09:00:00Z",
      updated_at: "2016-04-01T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Asmarom Legesse",
      publication_date: "2016",
      ownership: "library",
      ownership_label: "Library owned",
      category: "social_sciences",
      category_label: "Social sciences",
    },
    {
      id: 12,
      identifier: "CAT-012",
      title: "Ethiopian Manuscript Collection Catalogue",
      author: "Institute of Ethiopian Studies",
      resource_type: "manuscript",
      resource_type_label: "Manuscript",
      edition: "1st",
      publication_year: "2018",
      publisher: "Addis Ababa University",
      place_of_publication: "Addis Ababa",
      isbn_issn: "978-9994456234",
      language: "am",
      language_label: "Amharic",
      number_of_pages: "520",
      physical_format: "Hardcover",
      dimensions: "28 x 20 cm",
      illustrations: "Facsimile plates",
      ddc_classification: "091.63",
      ddc_description: "Manuscripts - Ethiopia",
      abstract_description:
        "Catalogue of the Ethiopian manuscript collection held at the Institute of Ethiopian Studies, with descriptions, provenance, and scholarly apparatus.",
      notes: "Critical reference for manuscript studies",
      keywords: "manuscripts, Ethiopia, Ge'ez, codicology, palaeography",
      access_level: "restricted",
      access_level_label: "Restricted",
      status: "published",
      status_label: "Published",
      published_at: "2018-09-01T00:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2018-08-01T09:00:00Z",
      updated_at: "2018-09-01T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Institute of Ethiopian Studies",
      publication_date: "2018",
      ownership: "library",
      ownership_label: "Library owned",
      category: "reference",
      category_label: "Reference",
    },
    {
      id: 13,
      identifier: "CAT-013",
      title: "Oromo-English Dictionary",
      author: "Tilahun Gamta",
      additional_contributors: "Compiled with assistance from Oromo Language Committee",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "3rd",
      publication_year: "2020",
      publisher: "Addis Ababa University Press",
      place_of_publication: "Addis Ababa",
      isbn_issn: "978-9994456456",
      language: "om",
      language_label: "Afaan Oromoo",
      number_of_pages: "672",
      physical_format: "Hardcover",
      dimensions: "24 x 17 cm",
      illustrations: "None",
      ddc_classification: "496.321",
      ddc_description: "Dictionaries - Oromo language",
      abstract_description:
        "Comprehensive bilingual dictionary with over 30,000 entries, including grammatical information, usage examples, and cultural notes.",
      notes: "Standard reference dictionary",
      keywords: "dictionary, Oromo, English, bilingual, vocabulary",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2020-02-15T00:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2020-01-10T09:00:00Z",
      updated_at: "2020-02-15T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Tilahun Gamta",
      publication_date: "2020",
      ownership: "library",
      ownership_label: "Library owned",
      category: "reference",
      category_label: "Reference",
    },
    {
      id: 14,
      identifier: "CAT-014",
      title: "Digital Archive of Oromo Folk Tales",
      author: "Oromo Cultural Center",
      resource_type: "digital_object",
      resource_type_label: "Digital object",
      edition: "1.0",
      publication_year: "2023",
      publisher: "Oromo Cultural Center",
      place_of_publication: "Finfinne",
      isbn_issn: "DOI: 10.5281/zenodo.1234567",
      language: "om",
      language_label: "Afaan Oromoo",
      number_of_pages: "",
      physical_format: "Website/Database",
      dimensions: "Online resource",
      illustrations: "Audio recordings, images",
      accompanying_materials: "Transcriptions and translations",
      ddc_classification: "398.20963",
      ddc_description: "Folklore - Africa - Ethiopia - Oromo",
      abstract_description:
        "An open-access digital archive containing 500+ Oromo folk tales with audio recordings, transcriptions in Afaan Oromoo, and English translations.",
      notes: "Continuously updated community project",
      keywords: "folk tales, oral literature, digital archive, audio, Afaan Oromoo",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2023-08-01T00:00:00Z",
      created_by: 3,
      created_by_name: "Curator",
      created_at: "2023-07-01T09:00:00Z",
      updated_at: "2023-08-01T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Oromo Cultural Center",
      publication_date: "2023",
      ownership: "library",
      ownership_label: "Library owned",
      category: "other",
      category_label: "Other",
    },
    {
      id: 15,
      identifier: "CAT-015",
      title: "Land Tenure Systems in Oromia",
      author: "Tadesse Wolde",
      resource_type: "report",
      resource_type_label: "Report",
      edition: "1st",
      publication_year: "2019",
      publisher: "Ethiopian Economic Association",
      place_of_publication: "Addis Ababa",
      isbn_issn: "978-9994456567",
      language: "en",
      language_label: "English",
      number_of_pages: "89",
      physical_format: "Paperback",
      dimensions: "24 x 17 cm",
      illustrations: "Tables, charts",
      ddc_classification: "333.30963",
      ddc_description: "Land economics - Ethiopia - Oromia",
      abstract_description:
        "Analysis of traditional and modern land tenure systems in the Oromia region, with policy recommendations for sustainable land management.",
      keywords: "land tenure, Oromia, agriculture, policy, Ethiopia",
      access_level: "member",
      access_level_label: "Members only",
      status: "published",
      status_label: "Published",
      published_at: "2019-11-01T00:00:00Z",
      created_by: 2,
      created_by_name: "Digital Archivist",
      created_at: "2019-10-01T09:00:00Z",
      updated_at: "2019-11-01T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Tadesse Wolde",
      publication_date: "2019",
      ownership: "external",
      ownership_label: "External",
      category: "social_sciences",
      category_label: "Social sciences",
    },
    {
      id: 16,
      identifier: "CAT-016",
      title: "Women in Oromo Society: Historical Perspectives",
      author: "Kadiro Elemo",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "1st",
      publication_year: "2022",
      publisher: "Oromo Studies Association",
      place_of_publication: "Minneapolis, MN",
      isbn_issn: "978-1569025890",
      language: "en",
      language_label: "English",
      number_of_pages: "267",
      physical_format: "Paperback",
      dimensions: "23 x 15 cm",
      illustrations: "Photographs, historical documents",
      ddc_classification: "305.40963",
      ddc_description: "Women's studies - Africa - Ethiopia - Oromo",
      abstract_description:
        "An exploration of the roles, status, and contributions of women in Oromo society from pre-colonial times to the present.",
      notes: "Based on oral histories and archival research",
      keywords: "women, gender, Oromo, history, Ethiopia, feminism",
      access_level: "public",
      access_level_label: "Public",
      status: "published",
      status_label: "Published",
      published_at: "2022-06-15T00:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2022-05-01T09:00:00Z",
      updated_at: "2022-06-15T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Kadiro Elemo",
      publication_date: "2022",
      ownership: "library",
      ownership_label: "Library owned",
      category: "history",
      category_label: "History",
    },
    {
      id: 17,
      identifier: "CAT-017",
      title: "Introduction to Library Classification Systems",
      author: "Melaku Assefa",
      resource_type: "ebook",
      resource_type_label: "E-book",
      edition: "1st",
      publication_year: "2023",
      publisher: "ILMDAS Press",
      place_of_publication: "Finfinne",
      isbn_issn: "978-9994456678",
      language: "en",
      language_label: "English",
      number_of_pages: "145",
      physical_format: "EPUB",
      dimensions: "Digital",
      illustrations: "Diagrams, tables",
      ddc_classification: "025.4",
      ddc_description: "Classification systems - Dewey Decimal Classification",
      abstract_description:
        "A practical guide to library classification focusing on DDC, with examples for Ethiopian and African library collections.",
      notes: "Training manual for library staff",
      keywords: "library classification, DDC, Dewey Decimal, cataloging, Ethiopia",
      access_level: "staff",
      access_level_label: "Staff only",
      status: "draft",
      status_label: "Draft",
      published_at: null,
      created_by: 2,
      created_by_name: "Digital Archivist",
      created_at: "2023-11-01T09:00:00Z",
      updated_at: "2023-11-15T09:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Melaku Assefa",
      publication_date: "2023",
      ownership: "library",
      ownership_label: "Library owned",
      category: "reference",
      category_label: "Reference",
    },
    {
      id: 18,
      identifier: "CAT-018",
      title: "Audio Recording: Oromo Traditional Songs",
      author: "Various Artists",
      additional_contributors: "Recorded by Oromo Cultural Center",
      resource_type: "audiobook",
      resource_type_label: "Audiobook",
      edition: "1st",
      publication_year: "2021",
      publisher: "Oromo Cultural Center",
      place_of_publication: "Finfinne",
      isbn_issn: "",
      language: "om",
      language_label: "Afaan Oromoo",
      number_of_pages: "",
      physical_format: "MP3 audio files",
      dimensions: "120 minutes total",
      illustrations: "",
      accompanying_materials: "Booklet with lyrics and translations",
      ddc_classification: "781.62963",
      ddc_description: "Folk music - Ethiopia - Oromo",
      abstract_description:
        "Collection of 25 traditional Oromo songs recorded in field sessions across Oromia, with accompanying booklet containing lyrics in Afaan Oromoo and English translations.",
      notes: "Field recordings from 2018-2020",
      keywords: "traditional music, songs, audio recording, Oromo culture, folklore",
      access_level: "member",
      access_level_label: "Members only",
      status: "published",
      status_label: "Published",
      published_at: "2021-12-01T00:00:00Z",
      created_by: 3,
      created_by_name: "Curator",
      created_at: "2021-11-01T09:00:00Z",
      updated_at: "2021-12-01T00:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Various Artists",
      publication_date: "2021",
      ownership: "library",
      ownership_label: "Library owned",
      category: "other",
      category_label: "Other",
    },
    {
      id: 19,
      identifier: "CAT-019",
      title: "Environmental Impact Assessment: Gilgel Gibe III Dam",
      author: "Ethiopian Electric Power Corporation",
      resource_type: "report",
      resource_type_label: "Report",
      edition: "Final",
      publication_year: "2015",
      publisher: "EEPCo",
      place_of_publication: "Addis Ababa",
      isbn_issn: "978-9994456789",
      language: "en",
      language_label: "English",
      number_of_pages: "450",
      physical_format: "Paperback",
      dimensions: "29 x 21 cm",
      illustrations: "Maps, technical diagrams, charts",
      ddc_classification: "333.9163",
      ddc_description: "Water resources development - Ethiopia - Omo River",
      abstract_description:
        "Comprehensive environmental and social impact assessment for the Gilgel Gibe III hydroelectric dam project on the Omo River.",
      notes: "Government technical report",
      keywords: "environmental impact, dam, hydroelectric, Omo River, Ethiopia, water resources",
      access_level: "restricted",
      access_level_label: "Restricted",
      status: "archived",
      status_label: "Archived",
      published_at: "2015-06-01T00:00:00Z",
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2015-05-01T09:00:00Z",
      updated_at: "2020-01-15T09:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Ethiopian Electric Power Corporation",
      publication_date: "2015",
      ownership: "external",
      ownership_label: "External",
      category: "science",
      category_label: "Science",
    },
    {
      id: 20,
      identifier: "CAT-020",
      title: "Oromo Proverbs and Wisdom Sayings",
      subtitle: "Collection and Analysis",
      author: "Mohammed Hassan",
      additional_contributors: "Collected from elders across Oromia",
      resource_type: "book",
      resource_type_label: "Book",
      edition: "1st",
      publication_year: "2024",
      publisher: "Oromo Studies Association",
      place_of_publication: "Minneapolis, MN",
      isbn_issn: "978-1569025999",
      language: "om",
      language_label: "Afaan Oromoo",
      number_of_pages: "198",
      physical_format: "Paperback",
      dimensions: "21 x 14 cm",
      illustrations: "None",
      ddc_classification: "398.963",
      ddc_description: "Proverbs - Africa - Ethiopia - Oromo",
      abstract_description:
        "A curated collection of 500+ Oromo proverbs with literal translations, cultural explanations, and thematic organization.",
      notes: "New acquisition - recently catalogued",
      keywords: "proverbs, wisdom, Oromo, oral tradition, culture, Afaan Oromoo",
      access_level: "public",
      access_level_label: "Public",
      status: "draft",
      status_label: "Draft",
      published_at: null,
      created_by: 1,
      created_by_name: "Librarian",
      created_at: "2024-01-10T09:00:00Z",
      updated_at: "2024-01-10T09:00:00Z",
      // Legacy fields for ResourceRegistry compatibility
      creator: "Mohammed Hassan",
      publication_date: "2024",
      ownership: "library",
      ownership_label: "Library owned",
      category: "other",
      category_label: "Other",
    },
  ]

  return baseRecords
}

/** Save mock data to localStorage */
export function saveMockData(records: BibliographicRecord[]): void {
  if (typeof window !== "undefined") {
    localStorage.setItem(MOCK_STORAGE_KEY, JSON.stringify(records))
  }
}

/** Get next available ID */
export function getNextId(records: BibliographicRecord[]): number {
  return records.length > 0 ? Math.max(...records.map((r) => r.id)) + 1 : 1
}

/** API functions (mock implementations for prototype) */
export async function fetchResources(): Promise<BibliographicRecord[]> {
  return initializeMockData()
}

export async function fetchResource(id: number): Promise<BibliographicRecord> {
  const records = initializeMockData()
  const record = records.find((r) => r.id === id)
  if (!record) throw new Error("Resource not found")
  return record
}

export async function fetchCatalogueMetadata(): Promise<CatalogueMetadata> {
  return DEFAULT_METADATA
}

export async function createResource(input: RecordInput): Promise<BibliographicRecord> {
  const records = initializeMockData()
  const newRecord: BibliographicRecord = {
    id: getNextId(records),
    identifier: generateIdentifier(),
    title: input.title,
    subtitle: input.subtitle,
    author: input.author,
    additional_contributors: input.additional_contributors,
    resource_type: input.resource_type,
    resource_type_label: RESOURCE_TYPE_LABELS[input.resource_type],
    edition: input.edition,
    publication_year: input.publication_year,
    publisher: input.publisher,
    place_of_publication: input.place_of_publication,
    isbn_issn: input.isbn_issn,
    language: input.language,
    language_label:
      DEFAULT_METADATA.languages.find((l) => l.value === input.language)?.label ?? input.language,
    number_of_pages: input.number_of_pages,
    physical_format: input.physical_format,
    dimensions: input.dimensions,
    illustrations: input.illustrations,
    accompanying_materials: input.accompanying_materials,
    ddc_classification: input.ddc_classification,
    ddc_description: input.ddc_description,
    abstract_description: input.abstract_description,
    notes: input.notes,
    keywords: input.keywords,
    access_level: input.access_level,
    access_level_label: ACCESS_LEVEL_LABELS[input.access_level],
    status: input.status,
    status_label:
      DEFAULT_METADATA.statuses.find((s) => s.value === input.status)?.label ?? input.status,
    published_at: input.status === "published" ? new Date().toISOString() : null,
    created_by: 1,
    created_by_name: "Current User",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    // Legacy fields for ResourceRegistry compatibility
    creator: input.author,
    publication_date: input.publication_year,
    ownership: "library",
    ownership_label: "Library owned",
    category: "other",
    category_label: "Other",
  }

  const updatedRecords = [...records, newRecord]
  saveMockData(updatedRecords)
  return newRecord
}

export async function updateResource(id: number, input: RecordInput): Promise<BibliographicRecord> {
  const records = initializeMockData()
  const index = records.findIndex((r) => r.id === id)
  if (index === -1) throw new Error("Resource not found")

  const existing = records[index]
  const updatedRecord: BibliographicRecord = {
    ...existing,
    title: input.title,
    subtitle: input.subtitle,
    author: input.author,
    additional_contributors: input.additional_contributors,
    resource_type: input.resource_type,
    resource_type_label: RESOURCE_TYPE_LABELS[input.resource_type],
    edition: input.edition,
    publication_year: input.publication_year,
    publisher: input.publisher,
    place_of_publication: input.place_of_publication,
    isbn_issn: input.isbn_issn,
    language: input.language,
    language_label:
      DEFAULT_METADATA.languages.find((l) => l.value === input.language)?.label ?? input.language,
    number_of_pages: input.number_of_pages,
    physical_format: input.physical_format,
    dimensions: input.dimensions,
    illustrations: input.illustrations,
    accompanying_materials: input.accompanying_materials,
    ddc_classification: input.ddc_classification,
    ddc_description: input.ddc_description,
    abstract_description: input.abstract_description,
    notes: input.notes,
    keywords: input.keywords,
    access_level: input.access_level,
    access_level_label: ACCESS_LEVEL_LABELS[input.access_level],
    status: input.status,
    status_label:
      DEFAULT_METADATA.statuses.find((s) => s.value === input.status)?.label ?? input.status,
    published_at:
      input.status === "published" && existing.status !== "published"
        ? new Date().toISOString()
        : existing.published_at,
    updated_at: new Date().toISOString(),
  }

  const updatedRecords = [...records]
  updatedRecords[index] = updatedRecord
  saveMockData(updatedRecords)
  return updatedRecord
}

export async function deleteResource(id: number): Promise<void> {
  const records = initializeMockData()
  const updatedRecords = records.filter((r) => r.id !== id)
  saveMockData(updatedRecords)
}

export async function publishResource(id: number): Promise<BibliographicRecord> {
  const records = initializeMockData()
  const index = records.findIndex((r) => r.id === id)
  if (index === -1) throw new Error("Resource not found")

  const existing = records[index]
  const updatedRecord: BibliographicRecord = {
    ...existing,
    status: "published",
    status_label: "Published",
    published_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  }

  const updatedRecords = [...records]
  updatedRecords[index] = updatedRecord
  saveMockData(updatedRecords)
  return updatedRecord
}

/** Legacy adapter: convert ResourceInput to RecordInput for backwards compatibility */
function toRecordInput(legacy: ResourceInput): RecordInput {
  return {
    title: legacy.title,
    subtitle: undefined,
    author: legacy.creator,
    additional_contributors: undefined,
    resource_type: legacy.resource_type,
    edition: undefined,
    publication_year: legacy.publication_date,
    publisher: undefined,
    place_of_publication: undefined,
    isbn_issn: undefined,
    language: legacy.language,
    number_of_pages: undefined,
    physical_format: undefined,
    dimensions: undefined,
    illustrations: undefined,
    accompanying_materials: undefined,
    ddc_classification: undefined,
    ddc_description: undefined,
    abstract_description: undefined,
    notes: undefined,
    keywords: undefined,
    access_level: legacy.access_level,
    status: "draft",
  }
}

/** Create a resource from legacy ResourceInput (for ResourceRegistry compatibility) */
export async function createLegacyResource(input: ResourceInput): Promise<BibliographicRecord> {
  return createResource(toRecordInput(input))
}

/** Update a resource from legacy ResourceInput (for ResourceRegistry compatibility) */
export async function updateLegacyResource(
  id: number,
  input: ResourceInput
): Promise<BibliographicRecord> {
  return updateResource(id, toRecordInput(input))
}

/** DDC Classification helper data */
export const DDC_MAIN_CLASSES: { code: string; label: string; description: string }[] = [
  {
    code: "000",
    label: "Computer science, information & general works",
    description: "Computer science, knowledge, systems, bibliography",
  },
  {
    code: "100",
    label: "Philosophy & psychology",
    description: "Philosophy, parapsychology, psychology, logic, ethics",
  },
  {
    code: "200",
    label: "Religion",
    description: "Natural theology, Bible, Christian theology, other religions",
  },
  {
    code: "300",
    label: "Social sciences",
    description: "Sociology, statistics, political science, economics, law, education",
  },
  {
    code: "400",
    label: "Language",
    description: "Linguistics, English, Germanic, Romance, other languages",
  },
  {
    code: "500",
    label: "Science",
    description: "Mathematics, astronomy, physics, chemistry, earth sciences, biology",
  },
  {
    code: "600",
    label: "Technology",
    description: "Medicine, engineering, agriculture, home management, manufacturing",
  },
  {
    code: "700",
    label: "Arts & recreation",
    description: "Civic art, sculpture, drawing, painting, photography, music, sports",
  },
  {
    code: "800",
    label: "Literature",
    description: "American, English, Germanic, Romance, other literatures, rhetoric",
  },
  {
    code: "900",
    label: "History & geography",
    description: "General geography, biography, ancient, European, Asian, African history",
  },
]

/** Search and filter records */
export function searchRecords(
  records: BibliographicRecord[],
  filters: CatalogueFilters
): PaginatedRecords {
  let filtered = [...records]

  // Search
  if (filters.search && filters.search.trim()) {
    const query = filters.search.trim().toLowerCase()
    filtered = filtered.filter(
      (r) =>
        r.title.toLowerCase().includes(query) ||
        r.author.toLowerCase().includes(query) ||
        (r.subtitle?.toLowerCase().includes(query) ?? false) ||
        (r.isbn_issn?.toLowerCase().includes(query) ?? false) ||
        (r.ddc_classification?.toLowerCase().includes(query) ?? false) ||
        (r.additional_contributors?.toLowerCase().includes(query) ?? false)
    )
  }

  // Filter by resource type
  if (filters.resource_type) {
    filtered = filtered.filter((r) => r.resource_type === filters.resource_type)
  }

  // Filter by publication year
  if (filters.publication_year) {
    filtered = filtered.filter((r) => r.publication_year === filters.publication_year)
  }

  // Filter by status
  if (filters.status) {
    filtered = filtered.filter((r) => r.status === filters.status)
  }

  // Sort
  const sortBy = filters.sort_by ?? "updated_at"
  const sortOrder = filters.sort_order ?? "desc"
  filtered.sort((a, b) => {
    let aVal: string | number = ""
    let bVal: string | number = ""

    switch (sortBy) {
      case "title":
        aVal = a.title.toLowerCase()
        bVal = b.title.toLowerCase()
        break
      case "author":
        aVal = a.author.toLowerCase()
        bVal = b.author.toLowerCase()
        break
      case "publication_year":
        aVal = parseInt(a.publication_year) || 0
        bVal = parseInt(b.publication_year) || 0
        break
      case "ddc_classification":
        aVal = a.ddc_classification?.toLowerCase() ?? ""
        bVal = b.ddc_classification?.toLowerCase() ?? ""
        break
      case "created_at":
        aVal = new Date(a.created_at).getTime()
        bVal = new Date(b.created_at).getTime()
        break
      case "updated_at":
      default:
        aVal = new Date(a.updated_at).getTime()
        bVal = new Date(b.updated_at).getTime()
        break
    }

    if (aVal < bVal) return sortOrder === "asc" ? -1 : 1
    if (aVal > bVal) return sortOrder === "asc" ? 1 : -1
    return 0
  })

  // Pagination
  const page = filters.page ?? 1
  const pageSize = filters.page_size ?? 20
  const total = filtered.length
  const totalPages = Math.ceil(total / pageSize)
  const start = (page - 1) * pageSize
  const paginatedRecords = filtered.slice(start, start + pageSize)

  return {
    records: paginatedRecords,
    total,
    page,
    page_size: pageSize,
    total_pages: totalPages,
  }
}

/** Get unique publication years from records */
export function getUniquePublicationYears(records: BibliographicRecord[]): string[] {
  const years = new Set(records.map((r) => r.publication_year).filter((y) => y))
  return Array.from(years).sort((a, b) => parseInt(b) - parseInt(a))
}

export function retryResourceIndex(id: number): Promise<Resource> {
  return sendJson(
    `/api/v1/catalogue/resources/${id}/reindex/`,
    undefined,
    "The search index could not be updated."
  )
}
