import os
import logging
from dotenv import load_dotenv
from urllib.parse import urlparse
import requests
from openai import OpenAI, RateLimitError
from tenacity import retry, stop_after_attempt, wait_random_exponential, retry_if_exception_type, before_sleep_log

# ---------------- Load environment variables ----------------
load_dotenv()

APOLLO_API_KEY = os.getenv("APOLLO_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

if not APOLLO_API_KEY:
    raise RuntimeError("APOLLO_API_KEY missing")
if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY missing")

# Disable OpenAI's built-in retries to avoid conflict with tenacity
openai_client = OpenAI(api_key=OPENAI_API_KEY, max_retries=0)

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


# ---------------- Retry Wrapper for OpenAI ----------------
@retry(
    wait=wait_random_exponential(min=5, max=180),  # Wait between 5-180 seconds
    stop=stop_after_attempt(8),  # Try 8 times total
    retry=retry_if_exception_type(RateLimitError),  # Only retry on rate limit errors
    before_sleep=before_sleep_log(logging.getLogger(), logging.WARNING)
)
def openai_completion(**kwargs):
    logging.info("Sending request to OpenAI for company summary...")
    return openai_client.chat.completions.create(**kwargs)


# ---------------- Build Elaborated Company Summary with OpenAI ----------------
def generate_company_summary(org: dict, company_name: str) -> str:
    if not org:
        return "No verified company data found from Apollo.io."

    logging.info(f"Generating AI-powered company summary for: {company_name}")

    prompt = f"""
You are a business research analyst.

Using ONLY the structured company data below, write a comprehensive 
professional company summary (5-8 sentences).

Rules:
- Do NOT guess or hallucinate
- Do NOT add external information
- Base everything strictly on the provided data
- Do NOT add introductions like "Here is a summary"
- Focus on: what the company does, industry, size, location, funding, key technologies
- Make it informative and useful for a sales professional

Company Data:
{org}
"""

    try:
        response = openai_completion(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You generate factual company summaries using provided data only."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )

        logging.info("Company summary generated successfully via OpenAI")
        return response.choices[0].message.content
    except Exception as e:
        logging.error(f"OpenAI summarization failed: {e}. Falling back to basic summary.")
        return generate_basic_company_summary(org)


# ---------------- Fallback Basic Summary (no AI) ----------------
def generate_basic_company_summary(org: dict) -> str:
    """Fallback summary generator without OpenAI"""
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

    return " ".join(parts)


# ---------------- ✅ MAIN FUNCTION USED BY BACKEND ----------------
def run_company_research(company_name: str, domain: str | None = None, website: str | None = None) -> dict:
    """
    Called for company enrichment using Apollo.io Organization Enrichment.
    Now includes OpenAI summarization for better insights.
    
    Returns:
        dict: {
            "summary": str,           # AI-generated company summary
            "products_services": str  # Products/services if available
        }
    """
    logging.info(f"Starting company research for: {company_name}")

    resolved_domain = resolve_domain(company_name, domain, website)
    if not resolved_domain:
        logging.warning("Unable to resolve domain; enrichment aborted.")
        return {
            "summary": "Unable to resolve company domain. Company research not available.",
            "products_services": None
        }

    org_data = fetch_company_data(resolved_domain)
    summary = generate_company_summary(org_data, company_name)
    
    # Extract products/services if available
    products_services = None
    if org_data:
        # Try different fields that might contain product info
        products = org_data.get("products")
        keywords = org_data.get("keywords", [])
        industries = org_data.get("industries", [])
        
        if products:
            products_services = products if isinstance(products, str) else ", ".join(products[:10])
        elif keywords:
            products_services = ", ".join(keywords[:10])
        elif industries:
            products_services = ", ".join(industries[:5])

    logging.info("Company research completed successfully")
    
    return {
        "summary": summary,
        "products_services": products_services
    }
