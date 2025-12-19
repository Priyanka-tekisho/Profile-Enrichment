import logging
import sys
import os
from datetime import datetime

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from supabase_client import supabase
from person_research import run_person_research
from company_research import run_company_research
from utils import extract_domain

logging.basicConfig(level=logging.INFO)


def find_existing_company(company_name: str, company_domain: str, website: str):
    """
    Find existing company by domain, website, or name (in priority order).
    Returns the company record if found, None otherwise.
    """
    # Priority 1: Match by domain (most reliable)
    if company_domain:
        result = supabase.table("company_research_records") \
            .select("*") \
            .eq("company_domain", company_domain) \
            .execute()
        if result.data:
            logging.info(f"Found existing company by domain: {company_domain}")
            return result.data[0]
    
    # Priority 2: Match by website
    if website:
        result = supabase.table("company_research_records") \
            .select("*") \
            .eq("company_website", website) \
            .execute()
        if result.data:
            logging.info(f"Found existing company by website: {website}")
            return result.data[0]
    
    # Priority 3: Match by company name (case-insensitive would be better but using exact match)
    if company_name:
        result = supabase.table("company_research_records") \
            .select("*") \
            .eq("company_name", company_name) \
            .execute()
        if result.data:
            logging.info(f"Found existing company by name: {company_name}")
            return result.data[0]
    
    return None


def process_lead(lead_id: int):
    try:
        # 1️⃣ Fetch lead
        logging.info(f"Fetching lead with id: {lead_id}")
        lead = supabase.table("leadq_profile_records") \
            .select("*") \
            .eq("id", lead_id) \
            .single() \
            .execute().data

        if not lead:
            logging.error(f"Lead not found with id: {lead_id}")
            return {"success": False, "error": "Lead not found"}

        person_name = lead.get("person_name", "")
        job_title = lead.get("job_title", "")
        company_name = lead.get("company_name", "")
        website = lead.get("website", "")
        email = lead.get("email", "")

        company_domain = extract_domain(website, email)

        # 2️⃣ PERSON RESEARCH (always run for new leads)
        logging.info(f"Person research started: {person_name}")

        person_summary = run_person_research(
            person_name=person_name,
            job_title=job_title,
            company_name=company_name
        )
        
        logging.info(f"Person summary result: {person_summary[:100] if person_summary else 'None'}...")

        # Update person research in database
        supabase.table("leadq_profile_records") \
            .update({
                "person_research_summary": person_summary,
                "updated_at": datetime.utcnow().isoformat()
            }) \
            .eq("id", lead_id) \
            .execute()

        # 3️⃣ COMPANY DEDUP CHECK - Find existing company
        existing_company = find_existing_company(company_name, company_domain, website)

        # 4️⃣ COMPANY LOGIC
        if existing_company:
            company_id = existing_company["id"]
            company_summary = existing_company.get("company_research_summary", "")
            logging.info(f"Company exists with id: {company_id}. Using existing research.")
        else:
            logging.info(f"Company not found. Running research for: {company_name}")

            company_summary = run_company_research(
                company_name=company_name,
                domain=company_domain,
                website=website
            )
            
            logging.info(f"Company summary result: {company_summary[:100] if company_summary else 'None'}...")

            insert_result = supabase.table("company_research_records") \
                .insert({
                    "company_name": company_name,
                    "company_domain": company_domain,
                    "company_website": website,
                    "company_research_summary": company_summary,
                    "last_researched_at": datetime.utcnow().isoformat()
                }) \
                .execute()
            
            company_id = insert_result.data[0]["id"]
            logging.info(f"New company created with id: {company_id}")

        # 5️⃣ LINK COMPANY → LEAD
        supabase.table("leadq_profile_records") \
            .update({
                "company_id": company_id,
                "updated_at": datetime.utcnow().isoformat()
            }) \
            .eq("id", lead_id) \
            .execute()
        
        logging.info("Lead processing completed successfully")
        
        return {
            "success": True,
            "lead_id": lead_id,
            "person_summary": person_summary,
            "company_id": company_id,
            "company_summary": company_summary,
            "is_new_company": existing_company is None
        }
        
    except Exception as e:
        logging.error(f"Error processing lead {lead_id}: {str(e)}")
        import traceback
        logging.error(traceback.format_exc())
        raise


def get_unprocessed_leads():
    """
    Get all leads that haven't been processed yet (no person_research_summary)
    """
    result = supabase.table("leadq_profile_records") \
        .select("id") \
        .is_("person_research_summary", "null") \
        .order("id", desc=False) \
        .execute()
    
    return result.data


def process_all_unprocessed_leads():
    """
    Process all leads that haven't been processed yet
    """
    import time
    
    unprocessed = get_unprocessed_leads()
    logging.info(f"Found {len(unprocessed)} unprocessed leads, starting research...")
    
    results = []
    for i, lead in enumerate(unprocessed):
        try:
            logging.info(f"Processing lead ID: {lead['id']}")
            result = process_lead(lead["id"])
            results.append(result)
            
            # Add delay between leads to respect OpenAI rate limits
            if i < len(unprocessed) - 1:  # Don't wait after last lead
                logging.info("Waiting 20 seconds before next lead (rate limit protection)...")
                time.sleep(20)
                
        except Exception as e:
            logging.error(f"Error processing lead {lead['id']}: {str(e)}")
            results.append({"lead_id": lead["id"], "success": False, "error": str(e)})
            # Wait even after errors to avoid hitting rate limits
            time.sleep(10)
    
    return results
