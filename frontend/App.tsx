import React, { useEffect, useState, useCallback, useRef } from 'react';
import { User, Building2, AlertCircle, Loader2 } from 'lucide-react';
import { subscribeToLeadChanges, unsubscribeFromChanges, subscribeToPersonResearchChanges } from './services/supabaseService';
import { checkResearchStatus, getLatestResearch, runPersonResearch, runCompanyResearch } from './services/apiService';
import { ResearchData, LoadingState } from './types';
import ResultCard from './components/ResultCard';
import SkeletonCard from './components/SkeletonCard';

const App: React.FC = () => {
  const [data, setData] = useState<ResearchData | null>(null);
  const [loading, setLoading] = useState<LoadingState>(LoadingState.IDLE);
  const [error, setError] = useState<string | null>(null);
  const [researchInProgress, setResearchInProgress] = useState(false);
  const isInitialLoad = useRef(true);

  // Initial load with loading state
  const loadData = useCallback(async () => {
    try {
      setLoading(LoadingState.LOADING);
      setError(null);
      const result = await getLatestResearch();
      setData(result);
      setLoading(LoadingState.SUCCESS);
    } catch (err) {
      console.error(err);
      setError('Failed to fetch research data. Please check your connection.');
      setLoading(LoadingState.ERROR);
    }
  }, []);

  // Silent refresh - doesn't show loading state, only updates if data changed
  const silentRefresh = useCallback(async () => {
    try {
      const result = await getLatestResearch();
      // Only update if the data actually changed (compare by id and summaries)
      if (result && (!data || 
          result.id !== data.id || 
          result.professional.summary !== data.professional.summary ||
          result.company.summary !== data.company.summary)) {
        console.log('Data changed, updating display');
        setData(result);
        setResearchInProgress(false);
      }
    } catch (err) {
      console.error('Silent refresh error:', err);
    }
  }, [data]);

  // Poll for research completion
  const pollForResearchCompletion = useCallback(async (contactId: string, maxAttempts = 30) => {
    setResearchInProgress(true);
    let attempts = 0;
    
    const poll = async (): Promise<void> => {
      try {
        const status = await checkResearchStatus(contactId);
        console.log('Research status:', status);
        
        if (status.fully_processed) {
          setResearchInProgress(false);
          await silentRefresh();
          return;
        }
        
        attempts++;
        if (attempts < maxAttempts) {
          setTimeout(poll, 2000);
        } else {
          setResearchInProgress(false);
          await silentRefresh();
        }
      } catch (err) {
        console.error('Error polling research status:', err);
        setResearchInProgress(false);
        await silentRefresh();
      }
    };
    
    poll();
  }, [silentRefresh]);

  // Handle new contact detected via real-time subscription
  const handleNewContact = useCallback(async (payload: any) => {
    console.log('New contact detected:', payload);
    const newContactId = payload.new?.id;
    const companyId = payload.new?.company_id;
    
    if (newContactId) {
      console.log('New contact added, triggering research...');
      setResearchInProgress(true);
      try {
        // Trigger both person and company research
        await runPersonResearch(newContactId);
        if (companyId) {
          await runCompanyResearch(companyId);
        }
        pollForResearchCompletion(newContactId);
      } catch (err) {
        console.error('Error triggering research:', err);
        setResearchInProgress(false);
        await silentRefresh();
      }
    }
  }, [silentRefresh, pollForResearchCompletion]);

  // Handle contact update
  const handleContactUpdate = useCallback(async (payload: any) => {
    console.log('Contact updated:', payload);
    await silentRefresh();
  }, [silentRefresh]);

  // Handle person research update (when research completes)
  const handleResearchUpdate = useCallback(async (payload: any) => {
    console.log('Person research updated:', payload);
    setResearchInProgress(false);
    await silentRefresh();
  }, [silentRefresh]);

  useEffect(() => {
    // Initial load with loading indicator
    if (isInitialLoad.current) {
      loadData();
      isInitialLoad.current = false;
    }

    // Subscribe to real-time changes on contacts
    const contactChannel = subscribeToLeadChanges(
      handleNewContact,
      handleContactUpdate
    );

    // Subscribe to person_research changes to detect when research completes
    const researchChannel = subscribeToPersonResearchChanges(
      handleResearchUpdate,
      handleResearchUpdate
    );

    // Poll every 15 seconds as backup - silent refresh (no flickering)
    const pollInterval = setInterval(() => {
      silentRefresh();
    }, 15000);

    // Cleanup on unmount
    return () => {
      unsubscribeFromChanges(contactChannel);
      unsubscribeFromChanges(researchChannel);
      clearInterval(pollInterval);
    };
  }, [loadData, silentRefresh, handleNewContact, handleContactUpdate, handleResearchUpdate]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 font-sans pb-20">
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Header Section */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-slate-900">Research Summary</h1>
          {researchInProgress && (
            <div className="flex items-center gap-2 mt-2 text-blue-600">
              <Loader2 size={16} className="animate-spin" />
              <span className="text-sm">Research in progress...</span>
            </div>
          )}
          {data && !researchInProgress && (
            <p className="text-slate-500 mt-1">
              Showing results for: <span className="font-medium text-slate-700">{data.professional.name}</span>
              {data.company.name && <span> at <span className="font-medium text-slate-700">{data.company.name}</span></span>}
            </p>
          )}
        </div>

        {/* Error State */}
        {loading === LoadingState.ERROR && (
          <div className="rounded-lg bg-red-50 border border-red-200 p-4 mb-8 flex items-start gap-3">
            <AlertCircle className="text-red-500 mt-0.5" size={20} />
            <div>
              <h3 className="font-semibold text-red-800">Error Loading Data</h3>
              <p className="text-red-700 text-sm mt-1">{error}</p>
            </div>
          </div>
        )}

        {/* No Data State */}
        {loading === LoadingState.SUCCESS && !data && (
          <div className="rounded-lg bg-slate-100 border border-slate-200 p-8 text-center">
            <p className="text-slate-600">No research data available.</p>
            <p className="text-slate-500 text-sm mt-2">Add a new lead in Supabase to see research results here.</p>
          </div>
        )}

        {/* Content Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          
          {/* Professional Research Section */}
          <section className="flex flex-col h-full">
            {loading === LoadingState.LOADING || !data ? (
              <SkeletonCard />
            ) : (
              <ResultCard 
                title="Professional Profile" 
                icon={User} 
                data={data.professional}
                colorTheme="blue"
              />
            )}
          </section>

          {/* Company Research Section */}
          <section className="flex flex-col h-full">
            {loading === LoadingState.LOADING || !data ? (
              <SkeletonCard />
            ) : (
              <ResultCard 
                title="Company Analysis" 
                icon={Building2} 
                data={data.company}
                colorTheme="blue"
              />
            )}
          </section>

        </div>
        
        {/* Footer */}
        {/* Footer without auto-update message */}

      </main>
    </div>
  );
};

export default App;