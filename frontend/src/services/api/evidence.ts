import type { AxiosInstance } from 'axios';

// The API signs exactly the canonical object checked by EvidenceService.
// Desktop never grants a remote page a BrowserWindow or a native file path.
function checkedObject(value: string, project: string, event: string, evidence: string) {
  const base = import.meta.env.VITE_DESKTOP_EVIDENCE_BASE_URL;
  if (!base || typeof value !== 'string' || value.length > 16384 || !value.startsWith(base)) {
    throw Error('Evidence unavailable');
  }
  const url = new URL(value);
  const parts = url.pathname.slice(new URL(base).pathname.length).split('/');
  if (url.protocol !== 'https:' || url.username || url.password || url.hash || !url.search ||
      !url.href.startsWith(base) || parts.length !== 9 || !parts.every(p => /^[\w-]+$/.test(p)) ||
      parts.join('/') !== 'tenant/'+parts[1]+'/project/'+project+'/event/'+event+'/evidence/'+evidence+'/blob') {
    throw Error('Evidence unavailable');
  }
  return url.href;
}

export const evidenceApi = (apiClient: AxiosInstance, projectId: string) => {
  async function signed(eventId: string, evidenceId: string, inline: boolean) {
    const response = await apiClient.get(
      `/projects/${projectId}/quality-events/${eventId}/evidence/${evidenceId}/download`,
      { params: inline ? { inline: true } : undefined }
    );
    const raw: string = response.data.download_url;
    return {
      url: window.qems ? checkedObject(raw, projectId, eventId, evidenceId) : raw,
      signal: response.config.signal as AbortSignal
    };
  }

  return {
    upload: async (eventId: string, file: File, title?: string, description?: string) => {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('title', title || file.name);
      if (description) formData.append('description', description);
      const response = await apiClient.post(`/projects/${projectId}/quality-events/${eventId}/evidence`, formData);
      return response.data;
    },

    getEvidenceList: async (eventId: string) => {
      const response = await apiClient.get(`/projects/${projectId}/quality-events/${eventId}/evidence`);
      return response.data;
    },

    getDownloadUrl: async (eventId: string, evidenceId: string, inline = false) =>
      (await signed(eventId, evidenceId, inline)).url,

    open: async (eventId: string, evidenceId: string, name: string, inline: boolean, current: () => boolean) => {
      const { url, signal } = await signed(eventId, evidenceId, inline);
      if (!current()) return;
      if (!window.qems) {
        window.open(url, '_blank', 'noopener,noreferrer');
        return;
      }
      if (inline) {
        const dialog = document.createElement('dialog');
        dialog.className = 'm-auto p-4';
        const close = document.createElement('button');
        close.textContent = 'Close preview';
        close.onclick = () => dialog.close();
        const frame = document.createElement('iframe');
        frame.title = 'Evidence preview';
        frame.setAttribute('sandbox', '');
        frame.referrerPolicy = 'no-referrer';
        frame.className = 'w-[80vw] h-[75vh]';
        frame.src = url;
        const remove = () => {
          dialog.remove();
          signal.removeEventListener('abort', remove);
        };
        signal.addEventListener('abort', remove, {once:true});
        dialog.onclose = remove;
        dialog.append(close,frame);
        document.body.append(dialog);
        dialog.showModal();
        return;
      }
      if (!name || name.length > 200 || /[<>:"/\\|?*]|\p{Cc}|\p{Cf}/u.test(name) ||
          /^(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9\u00B9\u00B2\u00B3]) *\./i.test(name) ||
          !/\.(pdf|png|jpe?g|webp|gif|csv|txt|docx?|xlsx|mp3|wav|m4a|ogg|webm)$/i.test(name)) {
        throw Error('Invalid evidence filename');
      }
      const response = await fetch(url, { signal, credentials:'omit', redirect:'error', cache:'no-store', referrerPolicy:'no-referrer' });
      const size = Number(response.headers.get('content-length'));
      const limit = 25 * 1024 * 1024;
      if (response.status !== 200 || !response.body || size > limit) {
        void response.body?.cancel().catch(() => {});
        throw Error('Download unavailable');
      }
      const reader = response.body.getReader();
      const chunks: BlobPart[] = [];
      let total = 0;
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        total += chunk.value.byteLength;
        if (total > limit) {
          await reader.cancel();
          throw Error('Download too large');
        }
        chunks.push(chunk.value);
      }
      if (!current() || signal.aborted) return;
      const link = document.createElement('a');
      link.href = URL.createObjectURL(new Blob(chunks,{type:'application/octet-stream'}));
      link.download = name;
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href), 30000);
    }
  };
};
