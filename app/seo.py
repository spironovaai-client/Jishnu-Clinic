from .content import CLINIC, DIRECTIONS, DOCTOR, OPEN_ALL_WEEK, PHONE


def medical_entities(origin):
    clinic = {
        "@type": "MedicalClinic",
        "@id": origin + "/#clinic",
        "name": CLINIC["name"],
        "alternateName": CLINIC["brand"],
        "url": origin + "/",
        "logo": origin + CLINIC["branding"]["logo"],
        "telephone": PHONE,
        "address": {"@type": "PostalAddress", **CLINIC["postal_address"]},
        "hasMap": DIRECTIONS,
        "medicalSpecialty": "https://schema.org/PrimaryCare",
    }
    if CLINIC.get("social_profiles"):
        clinic["sameAs"] = CLINIC["social_profiles"]
    if OPEN_ALL_WEEK:
        clinic["openingHoursSpecification"] = {
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": [f"https://schema.org/{day}" for day in (
                "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
            )],
            "opens": "00:00",
            "closes": "23:59",
        }
    doctor_url = origin + "/doctor"
    physician = {
        "@type": ["Physician", "IndividualPhysician", "Person"],
        "@id": doctor_url + "#doctor",
        "name": DOCTOR["name"],
        "url": doctor_url,
        "jobTitle": [*DOCTOR["designations"], DOCTOR["registration_title"]],
        "identifier": {
            "@type": "PropertyValue",
            "name": "Medical Registration No.",
            "value": DOCTOR["registration_number"],
        },
        "alumniOf": {"@type": "CollegeOrUniversity", "name": DOCTOR["college"]},
        "hasCredential": [
            {"@type": "EducationalOccupationalCredential", "name": qualification}
            for qualification in DOCTOR["qualifications"]
        ],
        "practicesAt": {"@id": clinic["@id"]},
        "medicalSpecialty": "https://schema.org/PrimaryCare",
        "availableService": {"@type": "MedicalTest", "name": "Ultrasound Scan", "url": origin + "/services/ultrasound"},
    }
    if DOCTOR["portrait"]:
        physician["image"] = f'{origin}/static/{DOCTOR["portrait"]}'
    return clinic, physician


def page_schema(origin, path, title, description, crumbs):
    canonical = origin + path
    website = {
        "@type": "WebSite", "@id": origin + "/#website",
        "name": CLINIC["brand"], "url": origin + "/", "inLanguage": "en-IN",
        "publisher": {"@id": origin + "/#clinic"},
    }
    webpage = {
        "@type": "WebPage", "@id": canonical + "#webpage",
        "url": canonical, "name": title, "description": description, "inLanguage": "en-IN",
        "isPartOf": {"@id": website["@id"]},
    }
    clinic, physician = medical_entities(origin)
    graph = [website, webpage, clinic]
    if path in {"/", "/about", "/doctor", "/services", "/services/ultrasound", "/medical-certificates"}:
        graph.append(physician)
        webpage["about"] = {"@id": physician["@id"]}
    if path in {"/", "/about", "/contact"}:
        webpage["mainEntity"] = {"@id": clinic["@id"]}
    elif path == "/doctor":
        webpage["mainEntity"] = {"@id": physician["@id"]}
    if crumbs:
        breadcrumb = {
            "@type": "BreadcrumbList", "@id": canonical + "#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": position, "name": name, "item": origin + url}
                for position, (name, url) in enumerate(crumbs, 1)
            ],
        }
        graph.append(breadcrumb)
        webpage["breadcrumb"] = {"@id": breadcrumb["@id"]}
    return {"@context": "https://schema.org", "@graph": graph}
