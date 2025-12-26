import { createClient, RealtimeChannel } from '@supabase/supabase-js';
import { ResearchData } from '../types';

// Initialize Supabase client
const supabaseUrl = import.meta.env.VITE_SUPABASE_URL || '';
const supabaseKey = import.meta.env.VITE_SUPABASE_ANON_KEY || '';

export const supabase = createClient(supabaseUrl, supabaseKey);

/**
 * Fetch company details by company_id (UUID)
 */
const fetchCompanyById = async (companyId: string) => {
  try {
    const { data, error } = await supabase
      .from('companies')
      .select('id, company_name, domain, website, address')
      .eq('id', companyId)
      .single();
    
    if (error) {
      console.error('Error fetching company by id:', error);
      return null;
    }
    
    return data;
  } catch (err) {
    console.error('Exception fetching company:', err);
    return null;
  }
};

/**
 * Fetch company research by company_id
 */
const fetchCompanyResearchById = async (companyId: string) => {
  try {
    const { data, error } = await supabase
      .from('company_research')
      .select('id, company_id, research_summary, products_services, researched_at, last_updated_at')
      .eq('company_id', companyId)
      .single();
    
    if (error) {
      console.error('Error fetching company research:', error);
      return null;
    }
    
    return data;
  } catch (err) {
    console.error('Exception fetching company research:', err);
    return null;
  }
};

/**
 * Fetch person research by contact_id
 */
const fetchPersonResearchByContactId = async (contactId: string) => {
  try {
    const { data, error } = await supabase
      .from('person_research')
      .select('id, contact_id, research_summary, linkedin_profile, researched_at, last_updated_at')
      .eq('contact_id', contactId)
      .single();
    
    if (error) {
      console.error('Error fetching person research:', error);
      return null;
    }
    
    return data;
  } catch (err) {
    console.error('Exception fetching person research:', err);
    return null;
  }
};

/**
 * Fetch contact emails
 */
const fetchContactEmails = async (contactId: string) => {
  try {
    const { data, error } = await supabase
      .from('contact_emails')
      .select('email, email_type, is_primary')
      .eq('contact_id', contactId)
      .order('is_primary', { ascending: false });
    
    if (error) {
      console.error('Error fetching contact emails:', error);
      return [];
    }
    
    return data || [];
  } catch (err) {
    console.error('Exception fetching contact emails:', err);
    return [];
  }
};

/**
 * Fetch the latest contact with research data from Supabase
 */
export const fetchResearchResults = async (): Promise<ResearchData | null> => {
  // Get the latest contact
  const { data: contacts, error: contactError } = await supabase
    .from('contacts_scanning')
    .select('id, full_name, job_title, company_id, address, event_type, scanned_at')
    .order('scanned_at', { ascending: false })
    .limit(1);

  if (contactError) {
    console.error('Error fetching contact:', contactError);
    throw contactError;
  }

  if (!contacts || contacts.length === 0) {
    console.log('No contacts found');
    return null;
  }

  const contact = contacts[0];
  console.log('Contact fetched:', contact);

  // Get person research
  const personResearch = await fetchPersonResearchByContactId(contact.id);
  console.log('Person research:', personResearch);

  // Get company and company research
  let company = null;
  let companyResearch = null;
  
  if (contact.company_id) {
    company = await fetchCompanyById(contact.company_id);
    companyResearch = await fetchCompanyResearchById(contact.company_id);
    console.log('Company:', company);
    console.log('Company research:', companyResearch);
  }

  // Get primary email
  const emails = await fetchContactEmails(contact.id);
  const primaryEmail = emails.find(e => e.is_primary)?.email || emails[0]?.email || '';

  // Format response for frontend
  const result: ResearchData = {
    id: contact.id,
    professional: {
      name: contact.full_name || '',
      role: contact.job_title || '',
      industry: '',
      summary: personResearch?.research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: personResearch?.last_updated_at || contact.scanned_at || new Date().toISOString()
    },
    company: {
      name: company?.company_name || '',
      industry: '',
      summary: companyResearch?.research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: companyResearch?.last_updated_at || new Date().toISOString()
    }
  };

  console.log('Final result:', result);
  return result;
};

/**
 * Fetch a specific contact by ID with full profile
 */
export const fetchContactById = async (contactId: string): Promise<ResearchData | null> => {
  const { data: contact, error: contactError } = await supabase
    .from('contacts_scanning')
    .select('id, full_name, job_title, company_id, address, event_type, scanned_at')
    .eq('id', contactId)
    .single();

  if (contactError || !contact) {
    console.error('Error fetching contact:', contactError);
    return null;
  }

  // Get person research
  const personResearch = await fetchPersonResearchByContactId(contact.id);

  // Get company and company research
  let company = null;
  let companyResearch = null;
  
  if (contact.company_id) {
    company = await fetchCompanyById(contact.company_id);
    companyResearch = await fetchCompanyResearchById(contact.company_id);
  }

  return {
    id: contact.id,
    professional: {
      name: contact.full_name || '',
      role: contact.job_title || '',
      industry: '',
      summary: personResearch?.research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: personResearch?.last_updated_at || contact.scanned_at || new Date().toISOString()
    },
    company: {
      name: company?.company_name || '',
      industry: '',
      summary: companyResearch?.research_summary || 'No research available yet.',
      keyInsights: [],
      metrics: [],
      lastUpdated: companyResearch?.last_updated_at || new Date().toISOString()
    }
  };
};

/**
 * Subscribe to real-time changes on the contacts_scanning table
 */
export const subscribeToContactChanges = (
  onInsert: (payload: any) => void,
  onUpdate: (payload: any) => void
): RealtimeChannel => {
  const channel = supabase
    .channel('contacts_scanning_changes')
    .on(
      'postgres_changes',
      {
        event: 'INSERT',
        schema: 'public',
        table: 'contacts_scanning'
      },
      (payload) => {
        console.log('New contact inserted:', payload);
        onInsert(payload);
      }
    )
    .on(
      'postgres_changes',
      {
        event: 'UPDATE',
        schema: 'public',
        table: 'contacts_scanning'
      },
      (payload) => {
        console.log('Contact updated:', payload);
        onUpdate(payload);
      }
    )
    .subscribe();

  return channel;
};

/**
 * Subscribe to real-time changes on person_research table
 */
export const subscribeToPersonResearchChanges = (
  onInsert: (payload: any) => void,
  onUpdate: (payload: any) => void
): RealtimeChannel => {
  const channel = supabase
    .channel('person_research_changes')
    .on(
      'postgres_changes',
      {
        event: 'INSERT',
        schema: 'public',
        table: 'person_research'
      },
      (payload) => {
        console.log('Person research inserted:', payload);
        onInsert(payload);
      }
    )
    .on(
      'postgres_changes',
      {
        event: 'UPDATE',
        schema: 'public',
        table: 'person_research'
      },
      (payload) => {
        console.log('Person research updated:', payload);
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

// Keep old function name for backward compatibility
export const subscribeToLeadChanges = subscribeToContactChanges;