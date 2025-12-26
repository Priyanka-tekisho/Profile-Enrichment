import os
import logging
import requests
from dotenv import load_dotenv
from urllib.parse import urlparse
from openai import OpenAI, RateLimitError
from tenacity import retry, stop_after_attempt, wait_random_exponential, retry_if_exception_type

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

# ---------------- Apollo Endpoint ----------------
PEOPLE_MATCH_URL = "https://api.apollo.io/api/v1/people/match"


def apollo_headers():
    return {
        "accept": "application/json",
        "Content-Type": "application/json",
        "x-api-key": APOLLO_API_KEY
    }


# ---------------- Helpers ----------------
def extract_domain(company_website: str | None) -> str | None:
    if not company_website:
        return None
    parsed = urlparse(
        company_website if company_website.startswith("http")
        else f"https://{company_website}"
    )
    return parsed.netloc.replace("www.", "") if parsed.netloc else None


# ---------------- Apollo Person Enrichment ----------------
def fetch_person_from_apollo(
    person_name: str,
    email: str | None = None,
    job_title: str | None = None,
    company_name: str | None = None,
    company_domain: str | None = None,
    company_website: str | None = None
) -> dict | None:
    logging.info(f"Fetching Apollo person enrichment for: {person_name}")

    payload = {
        "name": person_name,
        "reveal_personal_emails": False,
        "reveal_phone_number": False
    }

    # Email is the strongest matching signal
    if email:
        payload["email"] = email

    # Domain resolution: prefer company_domain, then extract from website
    if company_domain:
        payload["domain"] = company_domain
    else:
        domain = extract_domain(company_website)
        if domain:
            payload["domain"] = domain
        elif company_name:
            payload["organization_name"] = company_name

    if job_title:
        payload["title"] = job_title  # helps matching (optional)

    resp = requests.post(
        PEOPLE_MATCH_URL,
        headers=apollo_headers(),
        json=payload,
        timeout=20
    )

    if resp.status_code != 200:
        raise RuntimeError(f"Apollo people match error {resp.status_code}: {resp.text}")

    return resp.json().get("person")


# ---------------- Retry Wrapper for OpenAI ----------------
from tenacity import before_sleep_log

@retry(
    wait=wait_random_exponential(min=5, max=180),  # Wait between 5-180 seconds
    stop=stop_after_attempt(8),  # Try 8 times total
    retry=retry_if_exception_type(RateLimitError),  # Only retry on rate limit errors
    before_sleep=before_sleep_log(logging.getLogger(), logging.WARNING)
)
def openai_completion(**kwargs):
    logging.info("Sending request to OpenAI...")
    return openai_client.chat.completions.create(**kwargs)


# ---------------- Person Summary Generation ----------------
def generate_person_summary(person: dict, person_input: str) -> str:
    if not person:
        return "No verified professional data found from Apollo.io."

    logging.info(f"Generating person summary for: {person_input}")

    prompt = f"""
You are a profile enrichment analyst.

Using ONLY the structured person data below, write a factual
professional summary (4–6 sentences).

Rules:
- Do NOT guess
- Do NOT hallucinate
- Do NOT add external information
- Base everything strictly on the provided data
- Do NOT add introductions like "Here is a summary"

Person Data:
{person}
"""

    response = openai_completion(
        model="gpt-3.5-turbo",
        messages=[
            {"role": "system", "content": "You generate factual professional summaries using provided data only."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.2
    )

    logging.info("Person summary generated successfully")
    return response.choices[0].message.content


# ---------------- ✅ MAIN FUNCTION USED BY BACKEND ----------------
def run_person_research(
    person_name: str,
    email: str | None = None,
    job_title: str | None = None,
    company_name: str | None = None,
    company_domain: str | None = None,
    company_website: str | None = None
) -> dict:
    """
    Backend entry point for person research.

    Uses:
    - Apollo People Match for enrichment
    - OpenAI GPT-3.5-turbo for summarization
    
    Returns:
        dict: {
            "summary": str,       # Generated person summary
            "linkedin_url": str   # LinkedIn profile URL (if found)
        }
    """

    logging.info(f"Starting person research for: {person_name}")

    person = fetch_person_from_apollo(
        person_name=person_name,
        email=email,
        job_title=job_title,
        company_name=company_name,
        company_domain=company_domain,
        company_website=company_website
    )

    summary = generate_person_summary(
        person=person,
        person_input=f"{person_name} {job_title or ''} {company_name or ''}".strip()
    )

    # Extract LinkedIn URL from Apollo response
    linkedin_url = None
    if person:
        linkedin_url = person.get("linkedin_url")
        # Normalize LinkedIn URL if present
        if linkedin_url and not linkedin_url.startswith("http"):
            linkedin_url = f"https://{linkedin_url}"

    logging.info("Person research completed successfully")
    
    return {
        "summary": summary,
        "linkedin_url": linkedin_url
    }
