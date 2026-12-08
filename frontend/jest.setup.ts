import "@testing-library/jest-dom"

// Catalogue screens read the sample adapter in tests (lib/catalogueSample.ts), never the API.
process.env.NEXT_PUBLIC_CATALOGUE_SOURCE = "sample"
