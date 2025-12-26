import { ResearchData } from '../types';

const API_BASE_URL = 'http://127.0.0.1:8000';

// ==================== CONTACT INTERFACES ====================

export interface Contact {
  id: string;
  full_name: string;
  job_title: string;
  company_id: string;
  event_type: string;
  scanned_at: string;
}

export interface Company {
  id: string;
  company_name: string;
  domain: string;
  website: string;
  created_at: string;
}

export interface ResearchStatus {
  contact_id: string;
  company_id: string | null;
  person_research_complete: boolean;
  company_research_complete: boolean;
  fully_processed: boolean;
}

// ==================== CONTACT RETRIEVAL ====================

/**
 * Get the latest contact with full profile data
 */
export const getLatestResearch = async (): Promise<ResearchData | null> => {
  const response = await fetch(`${API_BASE_URL}/contacts/latest`);
  if (!response.ok) {
    if (response.status === 404) {
      return null;
    }
    throw new Error('Failed to fetch latest research');
  }
  return response.json();
};

/**
 * Get all contacts
 */
export const getAllContacts = async (): Promise<Contact[]> => {
  const response = await fetch(`${API_BASE_URL}/contacts`);
  if (!response.ok) {
    throw new Error('Failed to fetch contacts');
  }
  const data = await response.json();
  return data.contacts;
};

/**
 * Get a specific contact with full profile data
 */
export const getContactProfile = async (contactId: string): Promise<ResearchData> => {
  const response = await fetch(`${API_BASE_URL}/contact/${contactId}`);
  if (!response.ok) {
    throw new Error('Failed to fetch contact profile');
  }
  return response.json();
};

/**
 * Check research status for a contact
 */
export const checkResearchStatus = async (contactId: string): Promise<ResearchStatus> => {
  const response = await fetch(`${API_BASE_URL}/contact/${contactId}/research-status`);
  
  if (!response.ok) {
    throw new Error('Failed to check research status');
  }
  return response.json();
};

// ==================== PROFILE ENRICHMENT ====================

/**
 * Run person research for a contact (async - returns immediately)
 */
export const runPersonResearch = async (contactId: string): Promise<{ status: string; contact_id: string; message: string }> => {
  const response = await fetch(`${API_BASE_URL}/profile-enrichment/person/${contactId}`, {
    method: 'POST',
  });
  
  if (!response.ok) {
    throw new Error('Failed to start person research');
  }
  return response.json();
};

/**
 * Run person research synchronously (waits for completion)
 */
export const runPersonResearchSync = async (contactId: string): Promise<{
  success: boolean;
  contact_id: string;
  research_summary: string;
  linkedin_profile: string | null;
  is_new: boolean;
}> => {
  const response = await fetch(`${API_BASE_URL}/profile-enrichment/person/${contactId}/sync`, {
    method: 'POST',
  });
  
  if (!response.ok) {
    throw new Error('Failed to run person research');
  }
  return response.json();
};

/**
 * Run company research for a company (async - returns immediately)
 */
export const runCompanyResearch = async (companyId: string, forceRefresh: boolean = false): Promise<{ status: string; company_id: string; message: string }> => {
  const url = new URL(`${API_BASE_URL}/profile-enrichment/company/${companyId}`);
  if (forceRefresh) {
    url.searchParams.set('force_refresh', 'true');
  }
  
  const response = await fetch(url.toString(), {
    method: 'POST',
  });
  
  if (!response.ok) {
    throw new Error('Failed to start company research');
  }
  return response.json();
};

/**
 * Run company research synchronously (waits for completion)
 */
export const runCompanyResearchSync = async (companyId: string, forceRefresh: boolean = false): Promise<{
  success: boolean;
  company_id: string;
  research_summary: string;
  products_services: string | null;
  is_new: boolean;
  was_refreshed: boolean;
}> => {
  const url = new URL(`${API_BASE_URL}/profile-enrichment/company/${companyId}/sync`);
  if (forceRefresh) {
    url.searchParams.set('force_refresh', 'true');
  }
  
  const response = await fetch(url.toString(), {
    method: 'POST',
  });
  
  if (!response.ok) {
    throw new Error('Failed to run company research');
  }
  return response.json();
};

// ==================== COMPANIES ====================

/**
 * Get all companies
 */
export const getAllCompanies = async (): Promise<Company[]> => {
  const response = await fetch(`${API_BASE_URL}/companies`);
  if (!response.ok) {
    throw new Error('Failed to fetch companies');
  }
  const data = await response.json();
  return data.companies;
};
