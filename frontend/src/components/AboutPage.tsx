import React from "react"

type CoreValue = {
  english: string
  oromo: string
  amharic: string
}

const CORE_VALUES: CoreValue[] = [
  { english: "People-centred commitment", oromo: "Aantummaa Ummataa", amharic: "የሕዝብ ወገንተኝነት" },
  { english: "Respect for culture", oromo: "Kabaja Aadaa", amharic: "ባህልን ማክበር" },
  { english: "Professionalism", oromo: "Gahumsa Ogummaa", amharic: "የሙያ ብቃት" },
  { english: "Inclusive participation", oromo: "Hirmaachisummaa", amharic: "አሳታፊነት" },
  { english: "Teamwork", oromo: "Gareen Hojjechuu", amharic: "በቡድን መስራት" },
  { english: "Research ethics", oromo: "Naamusa Ogummaa", amharic: "የሙያ ስነምግባር" },
]

const ACTIVITIES = [
  {
    lead: "Research.",
    text: "Studies of Oromo history, culture, language and art, carried out with research ethics and professional standards.",
  },
  {
    lead: "Documentation and preservation.",
    text: "Collecting, describing and storing books, articles, images, audio and video, so the materials stay usable for future generations.",
  },
  {
    lead: "Publication and access.",
    text: "Sharing research results and collections with researchers, students and the public, in Afaan Oromoo, English and Amharic.",
  },
  {
    lead: "Contribution to development.",
    text: "Applying research to the economic and social development of the country, as set out in the mission.",
  },
]

const AUDIENCES = [
  {
    lead: "Researchers and students",
    text: "search the catalogue and the digital archive, and read approved materials.",
  },
  {
    lead: "Members",
    text: "borrow physical items, renew loans, pay fees, and keep track of their history.",
  },
  { lead: "The public", text: "can find open materials and learn about IQQO's work." },
  { lead: "Library and archive staff", text: "manage the collections and day-to-day services." },
]

export function AboutPage() {
  return (
    <article className="about-page">
      <header className="about-intro">
        <span className="about-breadcrumb">About</span>
        <h1>Oromia Research and Study Institute (IQQO)</h1>
        <p className="about-lead">
          IQQO is an independent research institute. It studies Oromo language, history, culture and
          art, and makes that knowledge available to the public and to the nation. ILMDAS is the
          digital library system that brings IQQO&apos;s collections together in one place.
        </p>
      </header>

      <hr className="about-divider" />

      <section className="about-section about-section-light" aria-labelledby="about-who-we-are">
        <h2 id="about-who-we-are">Who we are</h2>
        <div className="about-prose-grid">
          <p>
            IQQO carries out research on the Oromo people: their language, their history, their
            culture and their art. Its research is carried out in a scientific way, and its results
            are meant to be shared rather than kept in offices or on shelves.
          </p>
          <p>
            The institute also documents and preserves the materials that record Oromo knowledge,
            including books, articles, images, audio and video. Documenting and preserving these
            materials is part of the research itself, because later researchers depend on what is
            kept today.
          </p>
        </div>
      </section>

      <hr className="about-divider" />

      <section
        className="about-section about-section-tinted"
        aria-labelledby="about-vision-mission"
      >
        <h2 id="about-vision-mission">Vision and mission</h2>
        <div className="about-vm-grid">
          <p className="about-vm-card about-vm-vision">
            <strong>Vision.</strong> To raise the Oromo nation by making its language, history,
            culture and art the foundation of a free-thinking society, and to contribute to
            democratic system building in Ethiopia and the Horn of Africa.
          </p>
          <p className="about-vm-card about-vm-mission">
            <strong>Mission.</strong> To conduct scientific research on Oromo language, history,
            culture and art, and to contribute to the economic, social and national development of
            the country.
          </p>
        </div>
      </section>

      <hr className="about-divider" />

      <section className="about-section about-section-light" aria-labelledby="about-core-values">
        <h2 id="about-core-values">Core values</h2>
        <p className="about-section-intro">
          These values guide how IQQO works with its researchers, partners and the public.
        </p>
        <div className="about-values-grid">
          {CORE_VALUES.map((value) => (
            <div className="about-value" key={value.english}>
              <h3>{value.english}</h3>
              <p className="about-value-lang about-value-oromo" lang="om">
                {value.oromo}
              </p>
              <p className="about-value-lang about-value-amharic" lang="am">
                {value.amharic}
              </p>
            </div>
          ))}
        </div>
      </section>

      <hr className="about-divider" />

      <section className="about-section about-section-tinted" aria-labelledby="about-what-we-do">
        <h2 id="about-what-we-do">What IQQO does</h2>
        <div className="about-activities-grid">
          {ACTIVITIES.map((activity) => (
            <p key={activity.lead} className="about-activity-card">
              <strong>{activity.lead}</strong> {activity.text}
            </p>
          ))}
        </div>
      </section>

      <hr className="about-divider" />

      <section className="about-section about-section-light" aria-labelledby="about-ilmdas">
        <h2 id="about-ilmdas">About ILMDAS</h2>
        <div className="about-ilmdas-stack">
          <p>
            ILMDAS is the Integrated Library Management and Digital Archive System. It is a single
            web system that handles the library&apos;s daily work and gives the public one place to
            find and use IQQO&apos;s resources.
          </p>
          <p>
            For the public, ILMDAS offers a catalogue search that works in Afaan Oromoo, English and
            Amharic, including OCR text from scanned materials where that has been approved. Each
            result shows whether an item is available, and whether it can be viewed or downloaded.
          </p>
          <p>
            For library and archive staff, ILMDAS manages the catalogue, physical items, loans,
            returns and renewals, members, digital objects, and reports. Each action is recorded, so
            the library can show who changed what and when.
          </p>
          <p>
            For members, ILMDAS provides a personal account with loans, due dates and history,
            online payment of approved fees through CBE Birr and Telebirr, and access to the digital
            collections that a member is allowed to use.
          </p>
          <p>
            Some materials are open to everyone. Others are limited to members, to researchers with
            approval, or to staff. Access rules are set by IQQO for each item, and the system
            enforces them on every page, file and download.
          </p>
        </div>
      </section>

      <hr className="about-divider" />

      <section className="about-section about-section-warm" aria-labelledby="about-who-for">
        <h2 id="about-who-for">Who ILMDAS is for</h2>
        <ul className="about-audience-list">
          {AUDIENCES.map((audience) => (
            <li key={audience.lead}>
              <strong>{audience.lead}</strong> {audience.text}
            </li>
          ))}
        </ul>
      </section>

      <hr className="about-divider" />

      <section
        className="about-section about-section-dark"
        aria-labelledby="about-contact-background"
      >
        <h2 id="about-contact-background">Contact and background</h2>
        <p className="about-address">
          <strong>Address:</strong> Oromia Cultural Center (Giddugala Aadaa Oromoo), Addis Ababa,
          near Addis Ababa Stadium, Ras Mekonnen Avenue, Kirkos
        </p>
        <div className="about-background">
          <div className="about-detail">
            <h3>Established</h3>
            <p>
              <strong>Year established</strong>
              <br />
              2021 (2014 E.C.)
            </p>
          </div>
          <div className="about-detail">
            <h3>Legal basis</h3>
            <p>
              An autonomous regional executive organ of the Oromia National Regional State,
              established by Proclamation No. 242/2021
            </p>
          </div>
          <div className="about-detail">
            <h3>Core mandate</h3>
            <p>
              To conduct and oversee high-level research on Oromo language (including Afaan Oromo
              standardization and orthography), history, culture and arts, and to publish the
              findings and integrate them into formal education
            </p>
          </div>
        </div>
      </section>
    </article>
  )
}

export default AboutPage
