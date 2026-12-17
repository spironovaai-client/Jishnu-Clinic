# Clinic owner verification before publication

Confirm the items below with Dr. H. Anand or the clinic owner before publishing these changes to a public domain. Update the source data and rebuild the Cloudflare site after approval.

| Item | What to confirm |
| --- | --- |
| Doctor profile | Confirm MBBS from Madras Medical College (1998), the stated 27+ years of experience, the current designations, and the exact names and issuing institutions for FCIP and FIS. Confirm the research presentations and areas listed in the profile. |
| Professional registration | Confirm medical registration number **65446**, the registering council and current registration status. This is the doctor's professional registration. |
| Awards | Confirm the official Johnson Gold Medal name and the Tamil Nadu Government Best Doctor Award (2012). The Best Physician Award was supplied with conflicting years, **2016** and **2026**. Confirm the year and presenting authority before adding either detail. |
| Organization licence | Confirm the official organization licence name, number and scope, if applicable. The supplied description is “Medical Practitioner”. The licence field in `app/data/clinic.json` is separate from the professional registration and appears on the contact page only when marked verified. |
| Clinic and consultation hours | The site displays “Open 24 Hours · Monday to Sunday”. Review the wording before release. The appointment form accepts a preferred time and asks patients to wait for the clinic to confirm practitioner and service availability. |
| Specialist availability | Confirm practitioners, qualifications and availability before adding specialist cardiology, gynaecology, dermatology or paediatrics. These are separate from family physician consultations. |
| Ultrasound and diagnostic services | Confirm which services and scans are available and review any applicable facility or practitioner registrations. |
| Certificate authorization | Confirm the doctor's authorization, applicable forms, patient eligibility and examination requirements for each certificate listed in `app/data/certificates.json`. Add `"published": true` to an individual item only after confirming it. Until then the site presents the six categories for enquiry. |
| Photos and contact details | Review the supplied portrait of Dr. H. Anand on the homepage and doctor profile. The homepage hero is an illustration. Confirm the clinic's address, phone and WhatsApp number, and supply its public email, specific Maps listing and official social URLs if available. |
| Search and release | Confirm the public HTTPS domain and the Google Business Profile listing. Set `SITE_URL` for an indexable Cloudflare build, or `BASE_URL` and `INDEXING_ENABLED=true` for the live FastAPI site. Check the deployed canonical URLs, sitemap and robots file. The repository contains no Search Console verification tag or Analytics tag. |
