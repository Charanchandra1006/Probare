import React, { useCallback, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { SignOutButton, useAuth, useClerk } from '@clerk/clerk-react';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { authApi, AuthContextResponse, createClient, projectsApi, SessionOwner } from '../services/api';
import { workspaceApi } from '../services/api/workspace';
import { ALLOWED_USER_ROLES } from '../types';

export interface Workspace {
  api: ReturnType<typeof workspaceApi>;
  scopeKey: readonly string[];
  activeProjectId: string;
  sessionData: AuthContextResponse;
  setSelectedProjectId: (id: string) => void;
  refreshAccess: () => void;
  revokeAccess: () => void;
  current: () => boolean;
}

type RenderWorkspace = { children: (workspace: Workspace) => React.ReactNode };

export function PrivateSession({ children }: RenderWorkspace) {
  const clerk = useClerk();
  const { isLoaded, isSignedIn, userId, sessionId, orgId } = useAuth();
  const owner = useMemo<SessionOwner | null>(() => {
    if (!isLoaded || !isSignedIn || !sessionId || !userId) return null;
    const current = () => clerk.session?.id === sessionId && clerk.session.status === 'active'
      && clerk.user?.id === userId && (clerk.organization?.id ?? null) === (orgId ?? null);
    return { userId, sessionId, orgId: orgId ?? null, current,
      token: () => current() ? clerk.session!.getToken() : Promise.resolve(null) };
  }, [clerk, isLoaded, isSignedIn, userId, sessionId, orgId]);

  if (!owner || !owner.current()) return <Checking />;
  return <Access key={JSON.stringify([userId, sessionId, orgId])} owner={owner}>{children}</Access>;
}

const Checking = () => <p role="status">Checking account access.</p>;

function Access({ owner, children }: RenderWorkspace & { owner: SessionOwner }) {
  // Never put the pre-tenant response in a shared cache.
  const [account, setAccount] = useState<AuthContextResponse>();
  const [status, setStatus] = useState(0);
  const [creating, setCreating] = useState(false);
  const [creationError, setCreationError] = useState(false);
  const [selected, setSelected] = useState('');
  const pending = useRef<AbortController | null>(null);
  const mounted = useRef(false);
  const workspace = useRef<(() => void) | null>(null);
  const close = useCallback((code: number) => {
    pending.current?.abort();
    workspace.current?.();
    setAccount(undefined);
    setCreationError(false);
    setStatus(code);
  }, []);
  const verify = useCallback(async () => {
    if (!mounted.current || !owner.current()) return;
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    const client = createClient(owner, controller.signal, close);
    client.defaults.timeout = 15000;
    try {
      const me = await authApi(client).getMe();
      if (controller.signal.aborted || !owner.current()) return;
      if (!me.qems_user_id || !me.qems_tenant_id || me.external_subject !== owner.userId ||
          !Array.isArray(me.accessible_projects) || !me.project_roles ||
          !me.accessible_projects.every(id => /^[\w-]+$/.test(id) &&
            ALLOWED_USER_ROLES.includes(me.project_roles[id]))) {
        close(403);
        return;
      }
      setSelected(previous => previous || me.accessible_projects[0] || '');
      setAccount(me);
      setStatus(0);
    } catch (error: any) {
      if (!controller.signal.aborted) close(error.response?.status || 503);
    }
  }, [owner, close]);

  useLayoutEffect(() => {
    mounted.current = true;
    void verify();
    const hide = () => flushSync(() => close(0));
    const restore = () => { close(0); void verify(); };
    const focus = () => { if (!document.hidden) void verify(); };
    const interval = window.setInterval(focus, 30000);
    window.addEventListener('focus', focus);
    window.addEventListener('pagehide', hide);
    window.addEventListener('pageshow', restore);
    window.addEventListener('popstate', restore);
    document.addEventListener('visibilitychange', focus);
    return () => {
      mounted.current = false;
      pending.current?.abort();
      window.clearInterval(interval);
      window.removeEventListener('focus', focus);
      window.removeEventListener('pagehide', hide);
      window.removeEventListener('pageshow', restore);
      window.removeEventListener('popstate', restore);
      document.removeEventListener('visibilitychange', focus);
    };
  }, [verify, close]);

  if (!account && !status) return <Checking />;
  const project = selected || account?.accessible_projects[0];
  const select = (id: string) => {
    if (!account?.accessible_projects.includes(id) || !owner.current()) return;
    close(0);
    setSelected(id);
    void verify();
  };
  if (!account || !project || !account.accessible_projects.includes(project)) {
    return <main className="mx-auto mt-24 max-w-md space-y-4 p-6 text-center">
      <h1 className="text-xl font-bold">Unable to open Probare</h1>
      <p role="alert">{status === 401 ? 'Please sign out and sign in again.' :
        status && status !== 403 ? 'Sign-in is unavailable. Retry shortly or contact your administrator.' :
        'Ask your administrator to verify your account and approve access.'}</p>
      {account?.accessible_projects.map(id =>
        <button key={id} onClick={() => select(id)}>Open project {id}</button>)}
      {account?.can_create_project && <form onSubmit={async event => {
        event.preventDefault();
        const name = String(new FormData(event.currentTarget).get('name')).trim();
        if (!name || creating || !pending.current) return;
        const signal = pending.current.signal;
        setCreating(true);
        setCreationError(false);
        try {
          const client = createClient(owner, signal, close);
          await projectsApi(client).create(name, account.qems_tenant_id);
          if (!signal.aborted && owner.current()) setSelected('');
          void verify();
        } catch {
          if (!signal.aborted && owner.current()) setCreationError(true);
        } finally {
          setCreating(false);
        }
      }}>
        <input required name="name" aria-label="Project name" />
        <button disabled={creating}>Create Project</button>
        {creationError && <p role="alert">Could not confirm creation. Retry access before creating another project.</p>}
      </form>}
      <button className="mr-4 underline" onClick={() => { close(0); void verify(); }}>Retry</button>
      <SignOutButton redirectUrl="/login"><button className="underline">Sign out</button></SignOutButton>
    </main>;
  }
  const scopeKey = ['private', owner.userId, owner.sessionId, owner.orgId ?? '',
    account.qems_tenant_id, account.qems_user_id, project, account.project_roles[project]];
  const version = JSON.stringify([scopeKey, account.project_roles, account.can_create_project]);
  return <WorkspaceCache key={version} {...{ owner, account, project, scopeKey, workspace, select, verify, close }}>
    {children}
  </WorkspaceCache>;
}

function WorkspaceCache({ owner, account, project, scopeKey, workspace, select, verify, close, children }:
  RenderWorkspace & {
    owner: SessionOwner; account: AuthContextResponse; project: string; scopeKey: string[];
    workspace: React.MutableRefObject<(() => void) | null>; select: (id: string) => void;
    verify: () => void; close: (code: number) => void;
  }) {
  const [resources, setResources] = useState<{
    cache: QueryClient; api: Workspace['api']; current: () => boolean;
  }>();
  useLayoutEffect(() => {
    // Construct again on StrictMode remount. Retired transports never become current again.
    const controller = new AbortController();
    const cache = new QueryClient({ defaultOptions: {
      queries: { retry: false, refetchOnWindowFocus: false, staleTime: 300000 },
      mutations: { retry: false, networkMode: 'always' },
    } });
    const client = createClient(owner, controller.signal, close);
    const current = () => !controller.signal.aborted && owner.current();
    const dispose = () => {
      controller.abort();
      void cache.cancelQueries();
      cache.clear();
    };
    workspace.current = dispose;
    setResources({ cache, api: workspaceApi(client, project), current });
    return () => { dispose(); workspace.current = null; };
  }, [owner, project, workspace, close]);
  if (!resources?.current()) return <Checking />;
  const { current, cache, api } = resources;
  const role = account.project_roles[project];
  const permissions = ['CREATE_QUALITY_EVENT'];
  if (role !== 'Frontline Employee') permissions.push('EDIT_QUALITY_EVENT', 'canReviewRebuttal');
  return <QueryClientProvider client={cache}>
    {children({ api, scopeKey, activeProjectId: project, current,
      sessionData: { ...account, roles: [role], permissions },
      setSelectedProjectId: id => { if (current() && id !== project) select(id); },
      revokeAccess: () => { if (current()) close(403); },
      refreshAccess: () => { if (current()) verify(); } })}
    {import.meta.env.DEV && <ReactQueryDevtools initialIsOpen={false} />}
  </QueryClientProvider>;
}
