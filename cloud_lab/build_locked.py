"""Build a transaction that creates only new ecoon namespaces, all client access revoked."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
parts=[]
for file in ('db/postgres_draft.sql','deploy/02_read_rpc_REVIEW_ONLY.sql','deploy/03_monthly_rpc_REVIEW_ONLY.sql'):
 s=(ROOT/file).read_text()
 lines=[]
 for line in s.splitlines():
  if line.strip() in ('BEGIN;','COMMIT;'):continue
  if line.strip().startswith('GRANT ') and ' TO authenticated;' in line:continue
  lines.append(line)
 parts.append('\n'.join(lines))
locked="""-- SHARED-PROJECT PHASE 1 (explicit approval required): create isolated, EMPTY, inaccessible schemas.
-- Do not add API schemas to PostgREST, add users, or import data.
-- Do not write to existing public/private/auth/realtime schemas.
BEGIN;
SET LOCAL lock_timeout='2s';
SET LOCAL statement_timeout='30s';
"""+"\n".join(parts)+"""
REVOKE ALL ON SCHEMA ecoon,ecoon_api FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA ecoon FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA ecoon FROM PUBLIC,anon,authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ecoon,ecoon_api FROM PUBLIC,anon,authenticated;
COMMIT;
"""
assert 'REFERENCES auth.users' not in locked
assert 'GRANT ' not in '\n'.join(l for l in locked.splitlines() if not l.lstrip().startswith('--'))
(ROOT/'deploy/04_shared_project_LOCKED.sql').write_text(locked)
print('locked migration built',len(locked),'characters')
