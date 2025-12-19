import { ResearchData } from '../types';

const API_BASE_URL = 'http://127.0.0.1:8000';

/**
 * Get the latest research result from backend
 */
export const getLatestResearch = async (): Promise<ResearchData | null> => {
  const response = await fetch(`${API_BASE_URL}/leads/latest`);
  if (!response.ok) {
    throw new Error('Failed to fetch latest research');
  }
  return response.json();
};

export interface LeadInput {
  person_name: string;
  job_title?: string;
  company_name: string;
  website?: string;
  email?: string;
}

export interface Lead {
  id: number;
  person_name: string;
  job_title: string;
  company_name: string;
  website: string;
  email: string;
  person_research_summary: string;
  company_id: string;
  updated_at: string;
}

export interface ResearchStatus {
  lead_id: number;
  person_research_complete: boolean;
  company_linked: boolean;
  fully_processed: boolean;
}

/**
 * Get all leads from the backend
 */
export const getAllLeads = async (): Promise<Lead[]> => {
  const response = await fetch(`${API_BASE_URL}/leads`);
  if (!response.ok) {
    throw new Error('Failed to fetch leads');
  }
  const data = await response.json();
  return data.leads;
};

/**
 * Get a specific lead with formatted research data
 */
export const getLeadResearch = async (leadId: number): Promise<ResearchData> => {
  const response = await fetch(`${API_BASE_URL}/leads/${leadId}`);
  if (!response.ok) {
    throw new Error('Failed to fetch lead research');
  }
  return response.json();
};

/**
 * Create a new lead and run research
 */
export const createLeadAndRunResearch = async (lead: LeadInput): Promise<{ lead_id: number; status: string; message: string }> => {
  const response = await fetch(`${API_BASE_URL}/leads`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(lead),
  });
  
  if (!response.ok) {
    throw new Error('Failed to create lead');
  }
  return response.json();
};

/**
 * Run research for an existing lead
 */
export const runResearchForLead = async (leadId: number): Promise<{ status: string; lead_id: number; message: string }> => {
  const response = await fetch(`${API_BASE_URL}/run-research/${leadId}`, {
    method: 'POST',
  });
  
  if (!response.ok) {
    throw new Error('Failed to run research');
  }
  return response.json();
};

/**
 * Check research status for a lead
 */
export const checkResearchStatus = async (leadId: number): Promise<ResearchStatus> => {
  const response = await fetch(`${API_BASE_URL}/leads/${leadId}/research-status`);
  
  if (!response.ok) {
    throw new Error('Failed to check research status');
  }
  return response.json();
};

/**
 * Get unprocessed leads
 */
export const getUnprocessedLeads = async (): Promise<{ unprocessed_count: number; leads: { id: number }[] }> => {
  const response = await fetch(`${API_BASE_URL}/leads/unprocessed`);
  
  if (!response.ok) {
    throw new Error('Failed to get unprocessed leads');
  }
  return response.json();
};

/**
 * Process all unprocessed leads
 */
export const processAllUnprocessedLeads = async (): Promise<{ status: string; unprocessed_count: number; message: string }> => {
  const response = await fetch(`${API_BASE_URL}/leads/process-all`, {
    method: 'POST',
  });
  
  if (!response.ok) {
    throw new Error('Failed to process unprocessed leads');
  }
  return response.json();
};
