import { createClient, RealtimeChannel } from '@supabase/supabase-js';
import { ResearchData } from '../types';

// Initialize Supabase client
const supabaseUrl = import.meta.env.VITE_SUPABASE_URL || '';
const supabaseKey = import.meta.env.VITE_SUPABASE_ANON_KEY || '';

export const supabase = createClient(supabaseUrl, supabaseKey);

/**
 * Fetch company research by company_id (UUID)
 */
const fetchCompanyById = async (companyId: string) => {
  try {
    const { data, error } = await supabase
      .from('company_research_records')
      .select('id, company_name, company_domain, company_website, company_research_summary, last_researched_at')
      .eq('id', companyId);
    
    if (error) {
      console.error('Error fetching company by id:', error);
      return null;
    }
    
    return data && data.length > 0 ? data[0] : null;
  } catch (err) {
    console.error('Exception fetching company:', err);
    return null;
  }
};

/**
 * Fetch company research by company_name
 */
const fetchCompanyByName = async (companyName: string) => {
  try {
    const { data, error } = await supabase
      .from('company_research_records')
      .select('id, company_name, company_domain, company_website, company_research_summary, last_researched_at')
      .eq('company_name', companyName);
    
    if (error) {
      console.error('Error fetching company by name:', error);
      return null;
    }
    
    return data && data.length > 0 ? data[0] : null;
  } catch (err) {
    console.error('Exception fetching company by name:', err);
    return null;
  }
};

/**
 * Fetch the latest research result from Supabase
 */
export const fetchResearchResults = async (id?: string): Promise<ResearchData | null> => {
  // Get the latest lead with research data
  const { data: leads, error: leadError } = await supabase
    .from('leadq_profile_records')
    .select('*')
    .order('id', { ascending: false })
    .limit(1);

  if (leadError) {
    console.error('Error fetching lead:', leadError);
    throw leadError;
  }

  if (!leads || leads.length === 0) {
    console.log('No leads found');
    return null;
  }

  const lead = leads[0];
  console.log('Lead fetched:', lead);

  // Get company data
  let companyData = null;
  
  // First try by company_id if available
  if (lead.company_id) {
    console.log('Attempting to fetch company by id:', lead.company_id);
    companyData = await fetchCompanyById(lead.company_id);
  }
  
  // Fallback to company_name if no company_id or fetch failed
  if (!companyData && lead.company_name) {
    console.log('Attempting to fetch company by name:', lead.company_name);
    companyData = await fetchCompanyByName(lead.company_name);
  }

  console.log('Company data:', companyData);

  // Format response for frontend
  const result: ResearchData = {
    id: String(lead.id),
    professional: {
      name: lead.person_name || '',
      role: lead.job_title || '',
      industry: '',
      summary: lead.person_research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: lead.updated_at || new Date().toISOString()
    },
    company: {
      name: companyData?.company_name || lead.company_name || '',
      industry: '',
      summary: companyData?.company_research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: companyData?.last_researched_at || new Date().toISOString()
    }
  };

  console.log('Final result:', result);
  return result;
};

/**
 * Fetch a specific lead by ID
 */
export const fetchLeadById = async (leadId: number): Promise<ResearchData | null> => {
  const { data: lead, error: leadError } = await supabase
    .from('leadq_profile_records')
    .select('*')
    .eq('id', leadId)
    .single();

  if (leadError || !lead) {
    return null;
  }

  let companyData = null;
  if (lead.company_id) {
    const { data: company } = await supabase
      .from('company_research_records')
      .select('*')
      .eq('id', lead.company_id)
      .single();
    companyData = company;
  }

  return {
    id: String(lead.id),
    professional: {
      name: lead.person_name || '',
      role: lead.job_title || '',
      industry: '',
      summary: lead.person_research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: lead.updated_at || new Date().toISOString()
    },
    company: {
      name: lead.company_name || '',
      industry: '',
      summary: companyData?.company_research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: companyData?.last_researched_at || new Date().toISOString()
    }
  };
};

/**
 * Subscribe to real-time changes on the leads table
 */
export const subscribeToLeadChanges = (
  onInsert: (payload: any) => void,
  onUpdate: (payload: any) => void
): RealtimeChannel => {
  const channel = supabase
    .channel('leadq_profile_records_changes')
    .on(
      'postgres_changes',
      {
        event: 'INSERT',
        schema: 'public',
        table: 'leadq_profile_records'
      },
      (payload) => {
        console.log('New lead inserted:', payload);
        onInsert(payload);
      }
    )
    .on(
      'postgres_changes',
      {
        event: 'UPDATE',
        schema: 'public',
        table: 'leadq_profile_records'
      },
      (payload) => {
        console.log('Lead updated:', payload);
        onUpdate(payload);
      }
    )
    .subscribe();

  return channel;
};

/**
 * Unsubscribe from real-time changes
 */
export const unsubscribeFromChanges = (channel: RealtimeChannel): void => {
  supabase.removeChannel(channel);
};