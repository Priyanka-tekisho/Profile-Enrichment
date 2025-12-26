import logging
import sys
import os
from datetime import datetime, timedelta, timezone

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from supabase_client import supabase
from person_research import run_person_research
from company_research import run_company_research

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# TTL for company research (30 days)
COMPANY_RESEARCH_TTL_DAYS = 30


def get_contact_details(contact_id: str) -> dict | None:
    """
    Fetch contact details from contacts_scanning table.
    Returns: {full_name, job_title, company_id, address}
    """
    result = supabase.table("contacts_scanning") \
        .select("id, full_name, job_title, company_id, address") \
        .eq("id", contact_id) \
        .single() \
        .execute()
    
    return result.data if result.data else None


def get_contact_primary_email(contact_id: str) -> str | None:
    """
    Fetch the primary email for a contact from contact_emails table.
    Orders by is_primary DESC to get primary email first.
    """
    result = supabase.table("contact_emails") \
        .select("email") \
        .eq("contact_id", contact_id) \
        .order("is_primary", desc=True) \
        .limit(1) \
        .execute()
    
    return result.data[0]["email"] if result.data else None


def get_company_details(company_id: str) -> dict | None:
    """
    Fetch company details from companies table.
    Returns: {id, company_name, domain, website, address}
    """
    result = supabase.table("companies") \
        .select("id, company_name, domain, website, address") \
        .eq("id", company_id) \
        .single() \
        .execute()
    
    return result.data if result.data else None


def get_existing_person_research(contact_id: str) -> dict | None:
    """
    Check if person research already exists for this contact.
    """
    result = supabase.table("person_research") \
        .select("*") \
        .eq("contact_id", contact_id) \
        .execute()
    
    return result.data[0] if result.data else None


def get_existing_company_research(company_id: str) -> dict | None:
    """
    Check if company research already exists for this company.
    """
    result = supabase.table("company_research") \
        .select("*") \
        .eq("company_id", company_id) \
        .execute()
    
    return result.data[0] if result.data else None


def is_research_stale(researched_at: str | None, ttl_days: int = COMPANY_RESEARCH_TTL_DAYS) -> bool:
    """
    Check if research is older than TTL.
    Returns True if research should be refreshed.
    """
    if not researched_at:
        return True
    
    try:
        # Parse the timestamp (handle both with and without timezone)
        if researched_at.endswith('Z'):
            researched_at = researched_at[:-1] + '+00:00'
        
        researched_time = datetime.fromisoformat(researched_at)
        
        # Ensure timezone aware
        if researched_time.tzinfo is None:
            researched_time = researched_time.replace(tzinfo=timezone.utc)
        
        ttl_threshold = datetime.now(timezone.utc) - timedelta(days=ttl_days)
        return researched_time < ttl_threshold
    except Exception as e:
        logger.warning(f"Error parsing researched_at timestamp: {e}")
        return True


def run_person_research_for_contact(contact_id: str) -> dict:
    """
    Main entry point for person research.
    
    1. Fetch contact details from DB
    2. Fetch primary email from contact_emails
    3. Fetch company context from companies
    4. Build research input internally
    5. Call person research (Apollo + OpenAI)
    6. Store/update person_research table
    
    Returns: {success, contact_id, research_summary, linkedin_profile, is_new}
    """
    try:
        logger.info(f"Starting person research for contact_id: {contact_id}")
        
        # Step 1: Fetch contact details
        contact = get_contact_details(contact_id)
        if not contact:
            logger.error(f"Contact not found: {contact_id}")
            return {"success": False, "error": "Contact not found"}
        
        full_name = contact.get("full_name", "")
        job_title = contact.get("job_title")
        company_id = contact.get("company_id")
        
        logger.info(f"Contact found: {full_name}, job_title: {job_title}")
        
        # Step 2: Fetch primary email
        email = get_contact_primary_email(contact_id)
        logger.info(f"Primary email: {email}")
        
        # Step 3: Fetch company context
        company_name = None
        company_domain = None
        company_website = None
        
        if company_id:
            company = get_company_details(company_id)
            if company:
                company_name = company.get("company_name")
                company_domain = company.get("domain")
                company_website = company.get("website")
                logger.info(f"Company context: {company_name} ({company_domain})")
        
        # Step 4 & 5: Run person research (internally builds payload)
        research_result = run_person_research(
            person_name=full_name,
            email=email,
            job_title=job_title,
            company_name=company_name,
            company_domain=company_domain,
            company_website=company_website
        )
        
        research_summary = research_result.get("summary", "")
        linkedin_profile = research_result.get("linkedin_url")
        
        logger.info(f"Person research completed. Summary length: {len(research_summary)}")
        
        # Step 6: Check if person_research exists
        existing = get_existing_person_research(contact_id)
        
        now = datetime.now(timezone.utc).isoformat()
        
        if existing:
            # UPDATE existing record
            logger.info(f"Updating existing person_research record: {existing['id']}")
            supabase.table("person_research") \
                .update({
                    "research_summary": research_summary,
                    "linkedin_profile": linkedin_profile,
                    "last_updated_at": now
                }) \
                .eq("contact_id", contact_id) \
                .execute()
            
            is_new = False
        else:
            # INSERT new record
            logger.info("Creating new person_research record")
            supabase.table("person_research") \
                .insert({
                    "contact_id": contact_id,
                    "research_summary": research_summary,
                    "linkedin_profile": linkedin_profile,
                    "researched_at": now,
                    "last_updated_at": now
                }) \
                .execute()
            
            is_new = True
        
        logger.info(f"Person research saved successfully for contact_id: {contact_id}")
        
        return {
            "success": True,
            "contact_id": contact_id,
            "research_summary": research_summary,
            "linkedin_profile": linkedin_profile,
            "is_new": is_new
        }
        
    except Exception as e:
        logger.error(f"Error in person research for contact {contact_id}: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return {"success": False, "error": str(e)}


def run_company_research_for_company(company_id: str, force_refresh: bool = False) -> dict:
    """
    Main entry point for company research.
    
    1. Fetch company info from companies table
    2. Check if company_research exists + TTL check
    3. Run research if needed (or forced)
    4. Store/update company_research table
    
    Returns: {success, company_id, research_summary, products_services, is_new, was_refreshed}
    """
    try:
        logger.info(f"Starting company research for company_id: {company_id}")
        
        # Step 1: Fetch company info
        company = get_company_details(company_id)
        if not company:
            logger.error(f"Company not found: {company_id}")
            return {"success": False, "error": "Company not found"}
        
        company_name = company.get("company_name", "")
        domain = company.get("domain")
        website = company.get("website")
        
        logger.info(f"Company found: {company_name} ({domain})")
        
        # Step 2: Check existing research + TTL
        existing = get_existing_company_research(company_id)
        
        if existing and not force_refresh:
            researched_at = existing.get("researched_at")
            
            if not is_research_stale(researched_at):
                logger.info(f"Company research is fresh (within {COMPANY_RESEARCH_TTL_DAYS} days). Reusing existing.")
                return {
                    "success": True,
                    "company_id": company_id,
                    "research_summary": existing.get("research_summary"),
                    "products_services": existing.get("products_services"),
                    "is_new": False,
                    "was_refreshed": False,
                    "message": "Existing research reused (within TTL)"
                }
            else:
                logger.info("Company research is stale. Refreshing...")
        
        # Step 3: Run company research
        research_result = run_company_research(
            company_name=company_name,
            domain=domain,
            website=website
        )
        
        research_summary = research_result.get("summary", "")
        products_services = research_result.get("products_services")
        
        logger.info(f"Company research completed. Summary length: {len(research_summary)}")
        
        # Step 4: Store/update company_research
        now = datetime.now(timezone.utc).isoformat()
        
        if existing:
            # UPDATE existing record
            logger.info(f"Updating existing company_research record: {existing['id']}")
            supabase.table("company_research") \
                .update({
                    "research_summary": research_summary,
                    "products_services": products_services,
                    "last_updated_at": now
                }) \
                .eq("company_id", company_id) \
                .execute()
            
            is_new = False
            was_refreshed = True
        else:
            # INSERT new record
            logger.info("Creating new company_research record")
            supabase.table("company_research") \
                .insert({
                    "company_id": company_id,
                    "research_summary": research_summary,
                    "products_services": products_services,
                    "researched_at": now,
                    "last_updated_at": now
                }) \
                .execute()
            
            is_new = True
            was_refreshed = False
        
        logger.info(f"Company research saved successfully for company_id: {company_id}")
        
        return {
            "success": True,
            "company_id": company_id,
            "research_summary": research_summary,
            "products_services": products_services,
            "is_new": is_new,
            "was_refreshed": was_refreshed
        }
        
    except Exception as e:
        logger.error(f"Error in company research for company {company_id}: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return {"success": False, "error": str(e)}


def get_full_contact_profile(contact_id: str) -> dict | None:
    """
    Retrieve full contact profile with all related data.
    Used for the GET /contact/{contact_id} endpoint.
    
    Returns assembled data from:
    - contacts_scanning
    - contact_emails
    - contact_phones  
    - contact_websites
    - person_research
    - companies
    - company_research
    """
    try:
        # Fetch contact
        contact = get_contact_details(contact_id)
        if not contact:
            return None
        
        # Fetch emails
        emails_result = supabase.table("contact_emails") \
            .select("email, email_type, is_primary") \
            .eq("contact_id", contact_id) \
            .order("is_primary", desc=True) \
            .execute()
        emails = emails_result.data if emails_result.data else []
        
        # Fetch phones
        phones_result = supabase.table("contact_phones") \
            .select("phone_number, phone_type, is_primary") \
            .eq("contact_id", contact_id) \
            .order("is_primary", desc=True) \
            .execute()
        phones = phones_result.data if phones_result.data else []
        
        # Fetch websites
        websites_result = supabase.table("contact_websites") \
            .select("website_url") \
            .eq("contact_id", contact_id) \
            .execute()
        websites = websites_result.data if websites_result.data else []
        
        # Fetch person research
        person_research = get_existing_person_research(contact_id)
        
        # Fetch company and company research
        company = None
        company_research = None
        company_id = contact.get("company_id")
        
        if company_id:
            company = get_company_details(company_id)
            company_research = get_existing_company_research(company_id)
        
        return {
            "contact": contact,
            "emails": emails,
            "phones": phones,
            "websites": websites,
            "person_research": person_research,
            "company": company,
            "company_research": company_research
        }
        
    except Exception as e:
        logger.error(f"Error getting full contact profile: {str(e)}")
        return None
