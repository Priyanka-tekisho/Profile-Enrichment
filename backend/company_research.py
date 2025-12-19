import os
import logging
from dotenv import load_dotenv
from urllib.parse import urlparse
import requests

# ---------------- Load environment variables ----------------
load_dotenv()

APOLLO_API_KEY = os.getenv("APOLLO_API_KEY")
if not APOLLO_API_KEY:
    raise RuntimeError("APOLLO_API_KEY missing")

# ---------------- Logging configuration ----------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

# ---------------- Apollo Endpoints ----------------
ORG_ENRICH_URL = "https://api.apollo.io/api/v1/organizations/enrich"
ORG_SEARCH_URL = "https://api.apollo.io/api/v1/organizations/search"


def apollo_headers():
    return {
        "accept": "application/json",
        "Content-Type": "application/json",
        "x-api-key": APOLLO_API_KEY
    }


# ---------------- Helpers ----------------
def extract_domain(website: str | None) -> str | None:
    if not website:
        return None
    parsed = urlparse(website if website.startswith("http") else f"https://{website}")
    return parsed.netloc.replace("www.", "") if parsed.netloc else None


# ---------------- Resolve Domain ----------------
def resolve_domain(company_name: str, domain: str | None, website: str | None) -> str | None:
    if domain:
        return domain

    website_domain = extract_domain(website)
    if website_domain:
        return website_domain

    logging.info(f"Resolving domain using company name: {company_name}")

    payload = {
        "q_organization_name": company_name,
        "page": 1,
        "per_page": 1
    }

    resp = requests.post(
        ORG_SEARCH_URL,
        headers=apollo_headers(),
        json=payload,
        timeout=20
    )

    if resp.status_code != 200:
        logging.error(f"Org search failed: {resp.text}")
        return None

    orgs = resp.json().get("organizations", [])
    return orgs[0].get("primary_domain") if orgs else None


# ---------------- Fetch Company Data ----------------
def fetch_company_data(domain: str):
    logging.info(f"Fetching Apollo company enrichment for domain: {domain}")

    resp = requests.get(
        ORG_ENRICH_URL,
        headers=apollo_headers(),
        params={"domain": domain},
        timeout=20
    )

    if resp.status_code != 200:
        raise RuntimeError(f"Apollo enrich error {resp.status_code}: {resp.text}")

    logging.info("Company enrichment fetched successfully")
    return resp.json().get("organization")


# ---------------- Build Elaborated Company Summary ----------------
def generate_company_summary(org: dict) -> str:
    if not org:
        return "No verified company data found from Apollo.io."

    parts = []

    name = org.get("name", "This company")
    industry = org.get("industry")
    emp = org.get("estimated_num_employees")

    if industry:
        parts.append(f"{name} operates in the {industry} industry.")
    else:
        parts.append(f"{name} is an established organization.")

    if emp:
        parts.append(f"The company has approximately {emp} employees.")

    location = ", ".join(
        p for p in [org.get("city"), org.get("state"), org.get("country")] if p
    )
    if location:
        parts.append(f"It is headquartered in {location}.")

    if org.get("founded_year"):
        parts.append(f"The company was founded in {org['founded_year']}.")

    if org.get("annual_revenue_printed"):
        parts.append(f"Reported annual revenue is around {org['annual_revenue_printed']}.")

    if org.get("total_funding_printed"):
        parts.append(
            f"The company has raised a total funding of {org['total_funding_printed']}, "
            f"with the latest round being {org.get('latest_funding_stage')}."
        )

    techs = org.get("technology_names", [])
    if techs:
        parts.append(f"Key technologies include {', '.join(techs[:8])}.")

    if org.get("short_description"):
        parts.append(org["short_description"])

    #parts.append("Information sourced from Apollo.io Organization Enrichment.")

    return " ".join(parts)


# ---------------- ✅ MAIN FUNCTION USED BY BACKEND ----------------
def run_company_research(company_name: str, domain: str | None = None, website: str | None = None):
    """
    Called ONLY if the company does not exist in Table 2.
    Uses Apollo.io Organization Enrichment (NO LLM, NO scraping).
    """
    logging.info(f"Starting company research for: {company_name}")

    resolved_domain = resolve_domain(company_name, domain, website)
    if not resolved_domain:
        logging.warning("Unable to resolve domain; enrichment aborted.")
        return "Unable to resolve company domain. Company research not available."

    org_data = fetch_company_data(resolved_domain)
    summary = generate_company_summary(org_data)

    logging.info("Company research completed successfully")
    return summary
