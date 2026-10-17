'use client';
import { useState } from 'react';
import { api, ApiError, type Account } from '@/lib/api';
import { useProject } from '@/lib/project-context';
import { useResource } from '@/lib/use-resource';
import { useResearchText } from '@/lib/research-i18n';
import { Badge, ErrorState, Loading } from './ui';

const roles = ['admin', 'ml_engineer', 'researcher', 'annotator', 'reviewer', 'viewer'];
type Member = {
  user_id: string;
  role: string;
  email: string;
  display_name: string;
  is_active: boolean;
};
type Audit = {
  action: string;
  entity_id: string;
  actor_id: string;
  created_at: string;
  detail: Record<string, unknown>;
};
export function ProjectAdmin({ account }: { account: Account }) {
  const { projectId, project, selectProject } = useProject(account);
  if (project?.role !== 'admin')
    return <ErrorState error={new ApiError(403, 'Project administrator role required')} />;
  return (
    <Administration
      key={projectId}
      account={account}
      projectId={projectId}
      selectProject={selectProject}
    />
  );
}
function Administration({
  account,
  projectId,
  selectProject,
}: {
  account: Account;
  projectId: string;
  selectProject: (id: string) => void;
}) {
  const r = useResearchText();
  const members = useResource<Member[]>(`/projects/${projectId}/members`);
  const audit = useResource<Audit[]>(`/admin/audit?project_id=${projectId}`);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function memberChange(userId: string, role?: string) {
    setBusy(true);
    setError('');
    try {
      await api(`/projects/${projectId}/members/${userId}`, {
        method: role ? 'PUT' : 'DELETE',
        ...(role ? { body: JSON.stringify({ role }) } : {}),
      });
      if (userId === account.id) window.location.reload();
      else {
        members.reload();
        audit.reload();
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function add(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api(`/projects/${projectId}/members`, {
        method: 'POST',
        body: JSON.stringify({ email: form.get('email'), role: form.get('role') }),
      });
      members.reload();
      audit.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function project(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const created = await api<{ id: string }>('/projects', {
        method: 'POST',
        body: JSON.stringify({ code: form.get('code'), name: form.get('name') }),
      });
      selectProject(created.id);
      // Reload the account and shell membership caches after creating a new project.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign('/admin');
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      <div className="research-two-col">
        <form className="panel detail-panel research-form" onSubmit={add}>
          <h2>{r('addMember')}</h2>
          <p className="muted small">{r('memberHelp')}</p>
          <label>
            {r('accountEmail')}
            <input type="email" name="email" required maxLength={255} />
          </label>
          <label>
            {r('role')}
            <select name="role" defaultValue="viewer">
              {roles.map((role) => (
                <option key={role}>{role}</option>
              ))}
            </select>
          </label>
          <button className="button primary" disabled={busy}>
            {r('addMember')}
          </button>
        </form>
        <form className="panel detail-panel research-form" onSubmit={project}>
          <h2>{r('createProject')}</h2>
          <label>
            {r('projectCode')}
            <input name="code" required minLength={2} maxLength={64} pattern="[A-Za-z0-9_-]+" />
          </label>
          <label>
            {r('projectName')}
            <input name="name" required minLength={2} maxLength={160} />
          </label>
          <button className="button" disabled={busy}>
            {r('createProject')}
          </button>
        </form>
      </div>
      <section className="panel detail-panel">
        <h2>{r('projectMembers')}</h2>
        <p className="muted small">{r('lastAdmin')}</p>
        {members.loading ? (
          <Loading />
        ) : members.error ? (
          <ErrorState error={members.error} retry={members.reload} />
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>{r('accountEmail')}</th>
                  <th>{r('role')}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {members.data?.map((member) => (
                  <tr key={member.user_id}>
                    <td>
                      <strong>{member.display_name}</strong>
                      <p className="small muted">{member.email}</p>
                    </td>
                    <td>
                      <select
                        aria-label={`${r('role')} ${member.display_name}`}
                        value={member.role}
                        disabled={busy}
                        onChange={(e) => memberChange(member.user_id, e.target.value)}
                      >
                        {roles.map((role) => (
                          <option key={role}>{role}</option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <button
                        className="button small-button"
                        disabled={busy}
                        onClick={() => memberChange(member.user_id)}
                      >
                        {r('removeMember')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="panel detail-panel">
        <h2>{r('auditLog')}</h2>
        {audit.loading ? (
          <Loading />
        ) : audit.error ? (
          <ErrorState error={audit.error} retry={audit.reload} />
        ) : (
          <div className="research-list">
            {audit.data?.map((item, index) => (
              <div className="research-list-item" key={index}>
                <Badge>{item.action}</Badge>
                <div>
                  <code>{item.entity_id}</code>
                  <p className="small muted">{new Date(item.created_at).toLocaleString()}</p>
                  <pre className="small">{JSON.stringify(item.detail)}</pre>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
