from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
from services.research_runner import (
    run_person_research_for_contact,
    run_company_research_for_company,
    get_full_contact_profile
)
from supabase_client import supabase
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global flag to control the polling loop
polling_active = True


def get_contacts_without_research():
    """
    Find contacts that don't have person_research yet.
    Uses a LEFT JOIN approach via separate queries.
    """
    try:
        # Get all contact IDs
        contacts_result = supabase.table("contacts_scanning") \
            .select("id, company_id") \
            .order("scanned_at", desc=True) \
            .limit(50) \
            .execute()
        
        if not contacts_result.data:
            return []
        
        # Get all contact IDs that have person_research
        contact_ids = [c["id"] for c in contacts_result.data]
        
        researched_result = supabase.table("person_research") \
            .select("contact_id") \
            .in_("contact_id", contact_ids) \
            .execute()
        
        researched_ids = {r["contact_id"] for r in researched_result.data} if researched_result.data else set()
        
        # Return contacts without research
        unresearched = [c for c in contacts_result.data if c["id"] not in researched_ids]
        return unresearched
    except Exception as e:
        logger.error(f"Error finding unresearched contacts: {e}")
        return []


def get_companies_without_research(company_ids: list):
    """
    Find companies that don't have company_research yet.
    """
    if not company_ids:
        return []
    
    try:
        # Get all company_research records for these company IDs
        researched_result = supabase.table("company_research") \
            .select("company_id") \
            .in_("company_id", company_ids) \
            .execute()
        
        researched_ids = {r["company_id"] for r in researched_result.data} if researched_result.data else set()
        
        # Return company IDs without research
        return [cid for cid in company_ids if cid not in researched_ids]
    except Exception as e:
        logger.error(f"Error finding unresearched companies: {e}")
        return []


async def poll_for_new_contacts():
    """Background task that polls for new contacts without research every 10 seconds"""
    global polling_active
    logger.info("🚀 Starting background polling for new contacts...")
    
    while polling_active:
        try:
            # Find contacts without person research
            unresearched = get_contacts_without_research()
            
            if unresearched:
                logger.info(f"📋 Found {len(unresearched)} contacts without research")
                
                for contact in unresearched:
                    contact_id = contact["id"]
                    company_id = contact.get("company_id")
                    
                    try:
                        # Run person research
                        logger.info(f"🔍 Auto-triggering person research for contact: {contact_id}")
                        run_person_research_for_contact(contact_id)
                        
                        # Run company research if company exists and not researched
                        if company_id:
                            unresearched_companies = get_companies_without_research([company_id])
                            if unresearched_companies:
                                logger.info(f"🏢 Auto-triggering company research for: {company_id}")
                                run_company_research_for_company(company_id)
                        
                        logger.info(f"✅ Completed research for contact: {contact_id}")
                        
                        # Small delay between contacts to avoid rate limits
                        await asyncio.sleep(2)
                        
                    except Exception as e:
                        logger.error(f"❌ Error processing contact {contact_id}: {str(e)}")
                        await asyncio.sleep(5)
            else:
                logger.debug("No unresearched contacts found")
                
        except Exception as e:
            logger.error(f"Error in polling loop: {str(e)}")
        
        # Wait 10 seconds before next poll
        await asyncio.sleep(10)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifespan - start polling on startup, stop on shutdown"""
    global polling_active
    # Start the background polling task
    task = asyncio.create_task(poll_for_new_contacts())
    logger.info("✅ Background polling task started")
    yield
    # Stop polling on shutdown
    polling_active = False
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        logger.info("🛑 Background polling task stopped")


app = FastAPI(title="Profile Enrichment API", lifespan=lifespan)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {"status": "ok", "message": "Profile Enrichment API is running"}


# ==================== PROFILE ENRICHMENT ENDPOINTS ====================

@app.post("/profile-enrichment/person/{contact_id}")
def enrich_person(contact_id: str, background_tasks: BackgroundTasks):
    """
    Run person research for a contact.
    Called by Contact Capture service after inserting a new contact.
    """
    try:
        logger.info(f"Person enrichment requested for contact_id: {contact_id}")
        
        # Run research in background to avoid timeout
        background_tasks.add_task(run_person_research_for_contact, contact_id)
        
        return {
            "status": "started",
            "contact_id": contact_id,
            "message": "Person research started in background"
        }
    except Exception as e:
        logger.error(f"Error starting person enrichment: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/profile-enrichment/person/{contact_id}/sync")
def enrich_person_sync(contact_id: str):
    """
    Run person research synchronously (waits for completion).
    Use for testing or when immediate result is needed.
    """
    try:
        logger.info(f"Sync person enrichment requested for contact_id: {contact_id}")
        
        result = run_person_research_for_contact(contact_id)
        
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Research failed"))
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in sync person enrichment: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/profile-enrichment/company/{company_id}")
def enrich_company(company_id: str, background_tasks: BackgroundTasks, force_refresh: bool = False):
    """
    Run company research for a company.
    Called by Contact Capture service after inserting a new company.
    
    Query params:
        force_refresh: If true, ignore TTL and refresh research
    """
    try:
        logger.info(f"Company enrichment requested for company_id: {company_id}")
        
        # Run research in background to avoid timeout
        background_tasks.add_task(run_company_research_for_company, company_id, force_refresh)
        
        return {
            "status": "started",
            "company_id": company_id,
            "message": "Company research started in background"
        }
    except Exception as e:
        logger.error(f"Error starting company enrichment: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/profile-enrichment/company/{company_id}/sync")
def enrich_company_sync(company_id: str, force_refresh: bool = False):
    """
    Run company research synchronously (waits for completion).
    Use for testing or when immediate result is needed.
    """
    try:
        logger.info(f"Sync company enrichment requested for company_id: {company_id}")
        
        result = run_company_research_for_company(company_id, force_refresh)
        
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Research failed"))
        
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in sync company enrichment: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== CONTACT RETRIEVAL ENDPOINTS ====================

@app.get("/contact/{contact_id}")
def get_contact(contact_id: str):
    """
    Get full contact profile with all related data.
    This is a READ-ONLY endpoint - does NOT trigger research.
    
    Returns assembled data from:
    - contacts_scanning
    - contact_emails, contact_phones, contact_websites
    - person_research
    - companies
    - company_research
    """
    try:
        profile = get_full_contact_profile(contact_id)
        
        if not profile:
            raise HTTPException(status_code=404, detail="Contact not found")
        
        # Format response for frontend
        contact = profile["contact"]
        emails = profile["emails"]
        phones = profile["phones"]
        websites = profile["websites"]
        person_research = profile["person_research"]
        company = profile["company"]
        company_research = profile["company_research"]
        
        return {
            "id": contact_id,
            "professional": {
                "name": contact.get("full_name", ""),
                "role": contact.get("job_title", ""),
                "address": contact.get("address", ""),
                "emails": emails,
                "phones": phones,
                "websites": websites,
                "summary": person_research.get("research_summary") if person_research else "No research available yet.",
                "linkedin_profile": person_research.get("linkedin_profile") if person_research else None,
                "keyInsights": [],
                "metrics": [],
                "lastUpdated": person_research.get("last_updated_at", "") if person_research else ""
            },
            "company": {
                "id": company.get("id") if company else None,
                "name": company.get("company_name", "") if company else "",
                "domain": company.get("domain", "") if company else "",
                "website": company.get("website", "") if company else "",
                "address": company.get("address", "") if company else "",
                "summary": company_research.get("research_summary") if company_research else "No research available yet.",
                "products_services": company_research.get("products_services") if company_research else None,
                "keyInsights": [],
                "metrics": [],
                "lastUpdated": company_research.get("last_updated_at", "") if company_research else ""
            },
            "research_status": {
                "person_research_complete": person_research is not None,
                "company_research_complete": company_research is not None
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting contact: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/contact/{contact_id}/research-status")
def get_research_status(contact_id: str):
    """Check if research has been completed for a contact"""
    try:
        # Check contact exists
        contact_result = supabase.table("contacts_scanning") \
            .select("id, company_id") \
            .eq("id", contact_id) \
            .execute()
        
        if not contact_result.data:
            raise HTTPException(status_code=404, detail="Contact not found")
        
        contact = contact_result.data[0]
        company_id = contact.get("company_id")
        
        # Check person research
        person_result = supabase.table("person_research") \
            .select("id") \
            .eq("contact_id", contact_id) \
            .execute()
        has_person_research = bool(person_result.data)
        
        # Check company research
        has_company_research = False
        if company_id:
            company_result = supabase.table("company_research") \
                .select("id") \
                .eq("company_id", company_id) \
                .execute()
            has_company_research = bool(company_result.data)
        
        return {
            "contact_id": contact_id,
            "company_id": company_id,
            "person_research_complete": has_person_research,
            "company_research_complete": has_company_research,
            "fully_processed": has_person_research and has_company_research
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==================== LIST ENDPOINTS ====================

@app.get("/contacts")
def get_all_contacts():
    """Get all contacts with basic info"""
    try:
        result = supabase.table("contacts_scanning") \
            .select("id, full_name, job_title, company_id, event_type, scanned_at") \
            .order("scanned_at", desc=True) \
            .execute()
        return {"contacts": result.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/contacts/latest")
def get_latest_contact():
    """Get the latest contact with full profile data"""
    try:
        # Get the latest contact
        result = supabase.table("contacts_scanning") \
            .select("id") \
            .order("scanned_at", desc=True) \
            .limit(1) \
            .execute()
        
        if not result.data:
            return None
        
        contact_id = result.data[0]["id"]
        
        # Use the existing get_contact endpoint logic
        return get_contact(contact_id)
    except Exception as e:
        logger.error(f"Error getting latest contact: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/companies")
def get_all_companies():
    """Get all companies"""
    try:
        result = supabase.table("companies") \
            .select("id, company_name, domain, website, created_at") \
            .order("created_at", desc=True) \
            .execute()
        return {"companies": result.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
