export interface InsightPoint {
  label: string;
  value: string;
  trend?: 'up' | 'down' | 'neutral';
}

export interface ResearchProfile {
  name: string;
  role?: string;
  industry?: string;
  summary: string;
  keyInsights: string[];
  metrics?: InsightPoint[];
  lastUpdated: string;
}

export interface ResearchData {
  id: string;
  professional: ResearchProfile;
  company: ResearchProfile;
}

export enum LoadingState {
  IDLE = 'IDLE',
  LOADING = 'LOADING',
  SUCCESS = 'SUCCESS',
  ERROR = 'ERROR'
}