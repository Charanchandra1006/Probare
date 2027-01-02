import { PrivateSession, Workspace } from './PrivateSession';
import React, { createContext, useContext, useState, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  QualityEvent, QualityStatus, UserRole, ALLOWED_USER_ROLES, CalibrationSession, SLAPolicy,
  NotificationItem, AuditEvent, RebuttalRecord, RootCauseAnalysis,
  CorrectiveAction, EffectivenessReview, DisputeCategory, AppTheme,
  AppDensity, SavedViewType, RolePermissions
} from '../types';
import { useRoleNavigation } from '../hooks/useRoleNavigation';

export type NavSection = 'COMMAND CENTER' | 'MY WORK' | 'QUALITY EVENTS' | 'NEW ERROR' | 'DISPUTE CENTER' | 'EVIDENCE' | 'ROOT CAUSE' | 'CORRECTIVE ACTIONS' | 'CAPA' | 'CALIBRATION' | 'SOP ADVISOR' | 'QUALITY INTELLIGENCE' | 'REPORTS' | 'ADMINISTRATION';

export interface ToastMessage {
  id: string; type: 'success' | 'info' | 'warning' | 'error'; title: string; description?: string; message?: string;
}

// The backend is the source of truth for all role permissions.
// Role-based visibility is driven by sessionData.permissions.

interface QEMSContextType extends Workspace {
  currentRole: UserRole;
  setCurrentRole: (role: UserRole) => void;
  currentUser: { name: string; email: string; team: string; avatar: string };
  sessionData: any;
  taxonomy: any;
  projectUsers: any[];
  hasPermission: (permission: keyof RolePermissions | string) => boolean;
  theme: AppTheme; setTheme: (theme: AppTheme) => void; toggleTheme: () => void;
  activeSavedView: SavedViewType; setActiveSavedView: (view: SavedViewType) => void;
  paretoDrillDownCategory: string | null; setParetoDrillDownCategory: (category: string | null) => void;
  activeSection: NavSection; setActiveSection: (section: NavSection) => void;
  selectedEventId: string | null; setSelectedEventId: (id: string | null) => void;
  activeProjectId: string; setSelectedProjectId: (id: string) => void;
  events: QualityEvent[];
  calibrations: CalibrationSession[];
  slaPolicies: SLAPolicy[];
  notifications: NotificationItem[];
  toasts: ToastMessage[];
  addToast: (toast: Omit<ToastMessage, 'id'>) => void;
  removeToast: (id: string) => void;
  isCommandPaletteOpen: boolean; setIsCommandPaletteOpen: (open: boolean) => void;
  isAiDrawerOpen: boolean; setIsAiDrawerOpen: (open: boolean) => void;
  isNewErrorModalOpen: boolean; setIsNewErrorModalOpen: (open: boolean) => void;
  isProfileModalOpen: boolean; setIsProfileModalOpen: (open: boolean) => void;
  isLoginModalOpen: boolean; setIsLoginModalOpen: (open: boolean) => void;
  searchQuery: string; setSearchQuery: (query: string) => void;
  auditTrail: AuditEvent[];

  // Async Mutations
  addQualityEvent: (event: Omit<QualityEvent, 'id' | 'date' | 'history'>) => Promise<QualityEvent>;
  updateQualityEvent: (id: string, updates: Partial<QualityEvent>, auditReason?: string) => Promise<boolean>;
  submitRebuttal: (errorId: string, category: DisputeCategory, explanation: string, evidenceFiles: any[]) => Promise<void>;
  resolveRebuttal: (errorId: string, decision: 'Accept Error' | 'Overturn' | 'Partially Accept' | 'Escalate', rationale: string) => Promise<void>;
  saveRCA: (errorId: string, rca: RootCauseAnalysis, reviewedVersion: number | undefined) => Promise<void>;
  addCorrectiveAction: (errorId: string, action: Omit<CorrectiveAction, 'id' | 'errorId'>) => Promise<void>;
  updateCorrectiveActionStatus: (errorId: string, actionId: string, status: CorrectiveAction['status'], notes?: string) => Promise<void>;
  submitEffectivenessReview: (errorId: string, review: Omit<EffectivenessReview, 'id' | 'errorId'>) => Promise<void>;
  addDiscussionMessage: (errorId: string, message: string) => Promise<void>;
  markNotificationRead: (id: string) => Promise<void>;
  markAllNotificationsRead: () => Promise<void>;
  bulkAssign: (errorIds: string[], newOwner: string) => Promise<void>;
  bulkUpdateStatus: (errorIds: string[], newStatus: QualityEvent['status']) => Promise<void>;
  updateEventStatus?: (id: string, status: QualityStatus) => Promise<void>;
  resetDemoData: () => void;
  canTransitionStatus: (event: QualityEvent, targetStatus: QualityStatus) => { valid: boolean; message: string };
  getNextStatuses: (event: QualityEvent) => QualityStatus[];
}

const QEMSContext = createContext<QEMSContextType | undefined>(undefined);

// Legacy workflow helper preserved ONLY for frontend UI rendering logic.
// Actual transitions MUST be validated and authorized by the backend API.
const getNextStatuses = (event: QualityEvent): QualityStatus[] => {
  return ['Logged', 'Under Review', 'Rebuttal Pending', 'QA Review', 'Escalated', 'Manager Review', 'Overturned', 'Upheld', 'Corrective Action', 'Effectiveness Review', 'Closed'];
};

const validateStateTransition = (event: QualityEvent, targetStatus: QualityStatus) => {
  return { valid: true, message: 'Valid' };
};

export const QEMSProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  return <PrivateSession>{workspace =>
    <ProjectProvider {...workspace}>{children}</ProjectProvider>}
  </PrivateSession>;
};

function ProjectProvider({ children, ...workspace }: React.PropsWithChildren<Workspace>) {
  const { api, scopeKey, activeProjectId, sessionData, setSelectedProjectId, current } = workspace;
  const { eventsApi, rebuttalsApi, rcaApi, capaApi, effectivenessApi, notificationsApi,
    calibrationsApi, communicationsApi, projectsApi, auditApi, bulkApi } = api;
  const queryClient = useQueryClient();
  const currentRole = sessionData.project_roles[activeProjectId];
  const handleSetCurrentRole = (role: UserRole) => {
    if (role !== currentRole) addToast({ type: 'warning', title: 'Role not assigned to this project' });
  };

  // Data fetching
  const { data: events = [] } = useQuery({
    queryKey: [...scopeKey, 'events', currentRole, activeProjectId],
    queryFn: () => eventsApi.getEvents(),
    enabled: !!activeProjectId,
    refetchInterval: 60000
  });
  const { data: notifications = [] } = useQuery({
    queryKey: [...scopeKey, 'notifications', sessionData?.qems_user_id],
    queryFn: notificationsApi.getNotifications,
    enabled: !!sessionData?.qems_user_id,
    refetchInterval: 15000,
  });

  const { data: taxonomy } = useQuery({
    queryKey: [...scopeKey, 'taxonomy', activeProjectId],
    queryFn: () => projectsApi.getTaxonomy(activeProjectId),
    enabled: !!activeProjectId
  });

  const { data: roster } = useQuery({
    queryKey: [...scopeKey, 'projectUsers', activeProjectId],
    queryFn: async () => {
      const rows = await projectsApi.getUsers(activeProjectId);
      const self = rows.filter(u => u.id === sessionData.qems_user_id);
      if (self.length !== 1 || self[0].project_role !== currentRole) {
        workspace.revokeAccess();
        throw new Error('Project access changed');
      }
      return rows;
    },
    enabled: !!activeProjectId
  });

  const projectUsers = roster ?? [];
  const reviewer = !!roster && currentRole !== 'Frontline Employee';
  const { data: calibrationRows = [] } = useQuery({
    queryKey: [...scopeKey, 'calibrations', activeProjectId],
    queryFn: () => calibrationsApi.getCalibrations(activeProjectId),
    enabled: !!activeProjectId && reviewer,
  });
  const { data: auditTrailRaw = [] } = useQuery({
    queryKey: [...scopeKey, 'auditTrail', activeProjectId],
    queryFn: () => auditApi.getTrail(activeProjectId, { limit: 50 }),
    enabled: !!activeProjectId && reviewer
  });

  const calibrations = reviewer ? calibrationRows : [];
  const auditTrail: AuditEvent[] = React.useMemo(() => {
    if (!reviewer) return [];
    return (auditTrailRaw || []).map((log: any) => ({
      id: log.id,
      errorId: log.entity_id,
      who: log.actor_name || 'Project actor',
      role: 'System',
      what: log.action,
      when: log.timestamp || '',
      previousValue: log.old_value ? (typeof log.old_value === 'string' ? log.old_value : JSON.stringify(log.old_value)) : undefined,
      newValue: log.new_value ? (typeof log.new_value === 'string' ? log.new_value : JSON.stringify(log.new_value)) : undefined,
      reason: log.reason || undefined,
    }));
  }, [auditTrailRaw, reviewer]);

  const slaPolicies: SLAPolicy[] = React.useMemo(() => {
    return (taxonomy?.sla_policies || []).map((p: any) => ({
      id: p.id,
      name: p.name || `${p.severity} SLA`,
      processArea: p.process_id || p.processArea || 'All',
      severity: p.severity,
      resolutionTargetHours: p.target_hours ?? p.resolutionTargetHours,
      rebuttalWindowHours: p.rebuttal_window_hours ?? 48,
      qaResponseHours: p.qa_response_hours ?? 24,
      escalationWindowHours: p.escalation_window_hours ?? 72,
      warningThresholdPercent: p.warning_threshold_percent ?? 80,
    }));
  }, [taxonomy]);

  const allowedRoleNavItems = useRoleNavigation(currentRole, sessionData.can_create_project);
  const [activeSection, navigate] = useState<NavSection>(allowedRoleNavItems[0].id);
  const setActiveSection = (section: NavSection) => {
    if (current() && allowedRoleNavItems.some(item => item.id === section)) navigate(section);
  };

  useEffect(() => {
    const allowedIds = allowedRoleNavItems.map((item) => item.id);
    if (allowedIds.length > 0 && !allowedIds.includes(activeSection)) {
      if (current()) navigate(allowedIds[0]);
    }
  }, [current, activeSection, allowedRoleNavItems]);
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);

  // Modals & UI state
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isAiDrawerOpen, setIsAiDrawerOpen] = useState(false);
  const [isNewErrorModalOpen, setIsNewErrorModalOpen] = useState(false);
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);
  const [isLoginModalOpen, setIsLoginModalOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [activeSavedView, setActiveSavedView] = useState<SavedViewType>('ALL');
  const [paretoDrillDownCategory, setParetoDrillDownCategory] = useState<string | null>(null);

  const [theme, setTheme] = useState<AppTheme>('light');

  useEffect(() => {
    document.documentElement.classList.remove('dark');
  }, []);

  const toggleTheme = () => { /* Disabled */ };

  const hasPermission = (permission: keyof RolePermissions | string): boolean => {
    if (!sessionData?.permissions) return false;
    // Map frontend camelCase permission checks to backend SNAKE_CASE permissions if necessary,
    // or rely on explicit backend strings.
    return (sessionData.permissions as string[]).includes(permission as string);
  };

  const addToast = React.useCallback((toast: Omit<ToastMessage, 'id'>) => {
    if (!current()) return;
    const id = `toast-${Date.now()}`;
    const normalized: ToastMessage = { id, type: toast.type || 'info', title: toast.title || 'Notification', description: toast.description || toast.message || '' };
    setToasts(prev => [...prev.slice(-4), normalized]);
    if (window.qems?.notifications) void window.qems.notifications.show().catch(() => {});
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 4500);
  }, [current]);
  const removeToast = (id: string) => setToasts(prev => prev.filter(t => t.id !== id));

  useEffect(() => {
    const handleApiToast = (e: Event) => {
      if (current()) addToast((e as CustomEvent).detail);
    };
    window.addEventListener('probare:toast', handleApiToast);
    return () => window.removeEventListener('probare:toast', handleApiToast);
  }, [current, addToast]);

  const extractErrMsg = (err: any) => {
    const detail = err?.response?.data?.detail;
    const apiMsg = err?.response?.data?.error?.message;
    if (typeof detail === 'string') return detail;
    if (typeof apiMsg === 'string') return apiMsg;
    if (detail) return JSON.stringify(detail);
    return err?.message || 'Operation failed';
  };

  const invalidateWorkflowQueries = () => {
    queryClient.invalidateQueries({ queryKey: [...scopeKey, 'events'] });
    queryClient.invalidateQueries({ queryKey: [...scopeKey, 'notifications'] });
    queryClient.invalidateQueries({ queryKey: [...scopeKey, 'auditTrail'] });
  };

  const workflowError = (err: any) => {
    if (!current()) return;
    if (err?.response?.status === 409) {
      invalidateWorkflowQueries();
      return;
    }
    addToast({ type: 'error', title: 'Operation Failed', description: extractErrMsg(err) });
  };

  const createEventMutation = useMutation({
    mutationKey: [...scopeKey, 'createEventMutation'],
    mutationFn: eventsApi.createEvent,
    onSuccess: (newEv: QualityEvent) => {
      if (!current()) return;
      queryClient.setQueriesData<QualityEvent[]>({ queryKey: [...scopeKey, 'events'] }, (old) => {
        if (!Array.isArray(old)) return [newEv];
        return [newEv, ...old.filter((e) => e.id !== newEv.id)];
      });
      invalidateWorkflowQueries();
    },
    onError: workflowError,
  });

  const updateEventMutation = useMutation({
    mutationKey: [...scopeKey, 'updateEventMutation'],
    mutationFn: ({ id, data }: { id: string, data: Partial<QualityEvent> }) => eventsApi.updateEvent(id, data),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const statusMutation = useMutation({
    mutationKey: [...scopeKey, 'statusMutation'],
    mutationFn: ({ id, status, version }: { id: string, status: QualityStatus, version: number }) => eventsApi.updateStatus(id, status, version),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const rebuttalMutation = useMutation({
    mutationKey: [...scopeKey, 'rebuttalMutation'],
    mutationFn: ({ id, data }: { id: string, data: any }) => rebuttalsApi.submitRebuttal(id, data),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const resolveRebuttalMutation = useMutation({
    mutationKey: [...scopeKey, 'resolveRebuttalMutation'],
    mutationFn: ({ id, data }: { id: string, data: any }) => rebuttalsApi.resolveRebuttal(id, data),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const rcaMutation = useMutation({
    mutationKey: [...scopeKey, 'rcaMutation'],
    mutationFn: ({ id, rca }: { id: string, rca: RootCauseAnalysis & { expected_version: number } }) => rcaApi.saveRCA(id, rca),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const capaCreateMutation = useMutation({
    mutationKey: [...scopeKey, 'capaCreateMutation'],
    mutationFn: ({ id, capa }: { id: string, capa: any }) => capaApi.addCorrectiveAction(id, capa),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const capaUpdateMutation = useMutation({
    mutationKey: [...scopeKey, 'capaUpdateMutation'],
    mutationFn: ({ actionId, status, version, notes }: { actionId: string, status: string, version: number, notes?: string }) => capaApi.updateCorrectiveActionStatus(actionId, status, version, notes),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const effReviewMutation = useMutation({
    mutationKey: [...scopeKey, 'effReviewMutation'],
    mutationFn: ({ id, review }: { id: string, review: any }) => effectivenessApi.submitEffectivenessReview(id, review),
    onSuccess: invalidateWorkflowQueries,
    onError: workflowError,
  });

  const addQualityEvent = async (data: any) => {
    const res = await createEventMutation.mutateAsync(data);
    addToast({ type: 'success', title: `Event Created`, description: `Quality error logged.` });
    return res;
  };

  const versionFor = (id: string) => {
    const version = events.find(event => event.id === id)?.version;
    if (!version) throw new Error('Refresh the event before editing.');
    return version;
  };

  const updateQualityEvent = async (id: string, updates: Partial<QualityEvent>) => {
    await updateEventMutation.mutateAsync({ id, data: { ...updates, version: updates.version ?? versionFor(id) } });
    return true;
  };

  const updateEventStatus = async (id: string, status: QualityStatus) => {
    await statusMutation.mutateAsync({ id, status, version: versionFor(id) });
  };

  const submitRebuttal = async (errorId: string, category: DisputeCategory, explanation: string, evidenceFiles: any[]) => {
    await rebuttalMutation.mutateAsync({ id: errorId, data: { category, explanation, evidenceFiles, expected_version: versionFor(errorId) } });
    addToast({ type: 'info', title: 'Rebuttal Submitted' });
  };

  const resolveRebuttal = async (errorId: string, decision: any, rationale: string) => {
    await resolveRebuttalMutation.mutateAsync({ id: errorId, data: { decision, rationale, expected_version: versionFor(errorId) } });
    addToast({ type: 'success', title: 'Rebuttal Resolved' });
  };

  const saveRCA = async (errorId: string, rca: RootCauseAnalysis, reviewedVersion: number | undefined) => {
    if (!reviewedVersion || errorId !== rca.errorId || versionFor(errorId) !== reviewedVersion) {
      addToast({ type: 'warning', title: 'Review the latest event before saving RCA.' });
      throw new Error('Stale RCA draft');
    }
    await rcaMutation.mutateAsync({ id: errorId, rca: { ...rca, expected_version: reviewedVersion } });
    addToast({ type: 'success', title: 'RCA Saved' });
  };

  const addCorrectiveAction = async (errorId: string, action: any) => {
    await capaCreateMutation.mutateAsync({ id: errorId, capa: { ...action, expected_version: versionFor(errorId) } });
    addToast({ type: 'success', title: 'CAPA Added' });
  };

  const updateCorrectiveActionStatus = async (errorId: string, actionId: string, status: string, notes?: string) => {
    await capaUpdateMutation.mutateAsync({ actionId, status, notes, version: versionFor(errorId) });
  };

  const submitEffectivenessReview = async (errorId: string, review: any) => {
    await effReviewMutation.mutateAsync({ id: errorId, review: { ...review, expected_version: versionFor(errorId) } });
    addToast({ type: 'success', title: 'Effectiveness Review Logged' });
  };

  const addDiscussionMessage = async (errorId: string, message: string) => {
    await communicationsApi.postMessage(errorId, message);
    queryClient.invalidateQueries({ queryKey: [...scopeKey, 'communications', errorId] });
    queryClient.invalidateQueries({ queryKey: [...scopeKey, 'events'] });
    addToast({ type: 'success', title: 'Message Posted' });
  };

  const markNotificationRead = async (id: string) => {
    await notificationsApi.markRead(id);
    queryClient.invalidateQueries({ queryKey: [...scopeKey, 'notifications'] });
  };

  const markAllNotificationsRead = async () => {
    await notificationsApi.markAllRead();
    queryClient.invalidateQueries({ queryKey: [...scopeKey, 'notifications'] });
  };

  const bulkAssign = async (errorIds: string[], newOwner: string) => {
    try {
      await bulkApi.submitAssignJob(errorIds, newOwner);
      addToast({ type: 'success', title: 'Bulk Assignment Complete', description: 'Background job queued successfully.' });
      queryClient.invalidateQueries({ queryKey: [...scopeKey, 'events'] });
    } catch (err: any) {
      addToast({ type: 'error', title: 'Bulk Assignment Failed', description: err?.response?.data?.detail || err.message });
    }
  };

  const bulkUpdateStatus = async (errorIds: string[], newStatus: QualityStatus) => {
    try {
      await bulkApi.submitStatusUpdateJob(errorIds, newStatus);
      addToast({ type: 'success', title: 'Bulk Status Update Complete', description: 'Background job queued successfully.' });
      queryClient.invalidateQueries({ queryKey: [...scopeKey, 'events'] });
    } catch (err: any) {
      addToast({ type: 'error', title: 'Bulk Status Failed', description: err?.response?.data?.detail || err.message });
    }
  };

  const resetDemoData = () => { console.warn("Reset disabled in production context."); };

  const currentUser = {
    name: sessionData?.user_name || sessionData?.qems_user_id || 'System User',
    email: sessionData?.user_email || 'user@qems.internal',
    team: sessionData?.roles?.[0] || 'Operations',
    avatar: (sessionData?.user_name || 'SU').substring(0, 2).toUpperCase()
  };

  return (
    <QEMSContext.Provider value={{
      ...workspace,
      currentRole, setCurrentRole: handleSetCurrentRole, currentUser, sessionData, taxonomy, projectUsers, hasPermission,
      theme, setTheme, toggleTheme,
      activeSavedView, setActiveSavedView, paretoDrillDownCategory, setParetoDrillDownCategory,
      activeSection, setActiveSection, selectedEventId, setSelectedEventId,
      activeProjectId, setSelectedProjectId,
      events, calibrations, slaPolicies, notifications, toasts, addToast, removeToast,
      isCommandPaletteOpen, setIsCommandPaletteOpen, isAiDrawerOpen, setIsAiDrawerOpen,
      isNewErrorModalOpen, setIsNewErrorModalOpen, isProfileModalOpen, setIsProfileModalOpen,
      isLoginModalOpen, setIsLoginModalOpen, searchQuery, setSearchQuery, auditTrail,
      addQualityEvent, updateQualityEvent, updateEventStatus, submitRebuttal, resolveRebuttal,
      saveRCA, addCorrectiveAction, updateCorrectiveActionStatus, submitEffectivenessReview,
      addDiscussionMessage, markNotificationRead, markAllNotificationsRead, bulkAssign, bulkUpdateStatus,
      resetDemoData, canTransitionStatus: validateStateTransition, getNextStatuses
    }}>
      {children}
    </QEMSContext.Provider>
  );
};

export const useQEMS = () => {
  const context = useContext(QEMSContext);
  if (!context) throw new Error('useQEMS must be used within QEMSProvider');
  return context;
};
