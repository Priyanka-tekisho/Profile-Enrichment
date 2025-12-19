from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from contextlib import asynccontextmanager
import asyncio
from services.research_runner import process_lead, get_unprocessed_leads, process_all_unprocessed_leads
from supabase_client import supabase
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global flag to control the polling loop
polling_active = True


async def poll_for_new_leads():
    """Background task that polls for new unprocessed leads every 10 seconds"""
    global polling_active
    logger.info("Starting background polling for new leads...")
    
    while polling_active:
        try:
            unprocessed = get_unprocessed_leads()
            if unprocessed:
                logger.info(f"Found {len(unprocessed)} unprocessed leads, starting research...")
                for lead in unprocessed:
                    try:
                        logger.info(f"Processing lead ID: {lead['id']}")
                        process_lead(lead['id'])
                        logger.info(f"Completed research for lead ID: {lead['id']}")
                    except Exception as e:
                        logger.error(f"Error processing lead {lead['id']}: {str(e)}")
            else:
                logger.debug("No unprocessed leads found")
        except Exception as e:
            logger.error(f"Error in polling loop: {str(e)}")
        
        # Wait 10 seconds before next poll
        await asyncio.sleep(10)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifespan - start polling on startup, stop on shutdown"""
    global polling_active
    # Start the background polling task
    task = asyncio.create_task(poll_for_new_leads())
    logger.info("Background polling task started")
    yield
    # Stop polling on shutdown
    polling_active = False
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        logger.info("Background polling task stopped")


app = FastAPI(title="Profile Research API", lifespan=lifespan)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LeadInput(BaseModel):
    person_name: str
    job_title: Optional[str] = None
    company_name: str
    website: Optional[str] = None
    email: Optional[str] = None


@app.get("/")
def root():
    return {"status": "ok", "message": "Profile Research API is running"}


@app.get("/leads")
def get_all_leads():
    """Get all leads with their research data"""
    try:
        result = supabase.table("leadq_profile_records").select("*").order("id", desc=True).execute()
        return {"leads": result.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/leads/latest")
def get_latest_lead():
    """Get the latest lead with research data formatted for frontend"""
    try:
        # Get the latest lead
        result = supabase.table("leadq_profile_records") \
            .select("*") \
            .order("id", desc=True) \
            .limit(1) \
            .execute()
        
        if not result.data:
            return None
        
        lead = result.data[0]
        
        # Get company data if linked
        company_data = None
        if lead.get("company_id"):
            company_result = supabase.table("company_research_records") \
                .select("*") \
                .eq("id", lead["company_id"]) \
                .execute()
            if company_result.data:
                company_data = company_result.data[0]
        
        # If no company_id, try to find by company_name
        if not company_data and lead.get("company_name"):
            company_result = supabase.table("company_research_records") \
                .select("*") \
                .eq("company_name", lead["company_name"]) \
                .execute()
            if company_result.data:
                company_data = company_result.data[0]
        
        # Format response for frontend
        return {
            "id": str(lead["id"]),
            "professional": {
                "name": lead.get("person_name", ""),
                "role": lead.get("job_title", ""),
                "industry": "",
                "summary": lead.get("person_research_summary") or "No research available yet.",
                "keyInsights": [],
                "metrics": [],
                "lastUpdated": lead.get("updated_at") or ""
            },
            "company": {
                "name": company_data.get("company_name", "") if company_data else lead.get("company_name", ""),
                "industry": "",
                "summary": company_data.get("company_research_summary") if company_data else "No research available yet.",
                "keyInsights": [],
                "metrics": [],
                "lastUpdated": company_data.get("last_researched_at", "") if company_data else ""
            }
        }
    except Exception as e:
        logger.error(f"Error getting latest lead: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/leads/unprocessed")
def get_unprocessed():
    """Get all leads that haven't been processed yet"""
    try:
        leads = get_unprocessed_leads()
        return {"unprocessed_count": len(leads), "leads": leads}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/leads/process-all")
def process_all(background_tasks: BackgroundTasks):
    """Process all unprocessed leads in the background"""
    try:
        unprocessed = get_unprocessed_leads()
        if not unprocessed:
            return {"status": "No unprocessed leads found"}
        
        # Process in background to avoid timeout
        background_tasks.add_task(process_all_unprocessed_leads)
        
        return {
            "status": "Processing started",
            "unprocessed_count": len(unprocessed),
            "message": f"Processing {len(unprocessed)} leads in background"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/leads/{lead_id}")
def get_lead(lead_id: int):
    """Get a specific lead with research data formatted for frontend"""
    try:
        # Get lead data
        lead = supabase.table("leadq_profile_records") \
            .select("*") \
            .eq("id", lead_id) \
            .single() \
            .execute().data
        
        if not lead:
            raise HTTPException(status_code=404, detail="Lead not found")
        
        # Get company data if linked
        company_data = None
        if lead.get("company_id"):
            company_result = supabase.table("company_research_records") \
                .select("*") \
                .eq("id", lead["company_id"]) \
                .execute()
            if company_result.data:
                company_data = company_result.data[0]
        
        # If no company_id, try to find by company_name
        if not company_data and lead.get("company_name"):
            company_result = supabase.table("company_research_records") \
                .select("*") \
                .eq("company_name", lead["company_name"]) \
                .execute()
            if company_result.data:
                company_data = company_result.data[0]
        
        # Format response for frontend
        response = {
            "id": str(lead["id"]),
            "professional": {
                "name": lead.get("person_name", ""),
                "role": lead.get("job_title", ""),
                "industry": "",
                "summary": lead.get("person_research_summary") or "No research available yet.",
                "keyInsights": [],
                "metrics": [],
                "lastUpdated": lead.get("updated_at", "")
            },
            "company": {
                "name": company_data.get("company_name", "") if company_data else lead.get("company_name", ""),
                "industry": "",
                "summary": company_data.get("company_research_summary") if company_data else "No research available yet.",
                "keyInsights": [],
                "metrics": [],
                "lastUpdated": company_data.get("last_researched_at", "") if company_data else ""
            }
        }
        
        return response
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting lead: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/leads/{lead_id}/research-status")
def get_research_status(lead_id: int):
    """Check if research has been completed for a lead"""
    try:
        lead = supabase.table("leadq_profile_records") \
            .select("id, person_research_summary, company_id") \
            .eq("id", lead_id) \
            .single() \
            .execute().data
        
        if not lead:
            raise HTTPException(status_code=404, detail="Lead not found")
        
        has_person_research = bool(lead.get("person_research_summary"))
        has_company_link = bool(lead.get("company_id"))
        
        return {
            "lead_id": lead_id,
            "person_research_complete": has_person_research,
            "company_linked": has_company_link,
            "fully_processed": has_person_research and has_company_link
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/leads")
def create_lead(lead: LeadInput, background_tasks: BackgroundTasks):
    """Create a new lead and trigger research in background"""
    try:
        # Insert new lead
        result = supabase.table("leadq_profile_records").insert({
            "person_name": lead.person_name,
            "job_title": lead.job_title,
            "company_name": lead.company_name,
            "website": lead.website,
            "email": lead.email
        }).execute()
        
        new_lead = result.data[0]
        lead_id = new_lead["id"]
        
        # Run research in background
        background_tasks.add_task(process_lead, lead_id)
        
        return {
            "status": "success",
            "lead_id": lead_id,
            "message": "Lead created. Research started in background."
        }
    except Exception as e:
        logger.error(f"Error creating lead: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/run-research/{lead_id}")
def run_research(lead_id: int, background_tasks: BackgroundTasks):
    """Run research for an existing lead"""
    try:
        # Check if lead exists
        lead = supabase.table("leadq_profile_records") \
            .select("id") \
            .eq("id", lead_id) \
            .execute()
        
        if not lead.data:
            raise HTTPException(status_code=404, detail="Lead not found")
        
        # Run research in background
        background_tasks.add_task(process_lead, lead_id)
        
        return {
            "status": "Research started",
            "lead_id": lead_id,
            "message": "Research running in background. Check status with /leads/{lead_id}/research-status"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error running research: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
