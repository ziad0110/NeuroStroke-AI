import { randomBytes } from 'node:crypto';
import { writeFile } from 'node:fs/promises';
const secret = () => randomBytes(32).toString('hex');
// CI only: creates fresh ephemeral credentials without printing them.
if (!process.env.CI) throw new Error('Use setup-local.ps1 or setup-docker.ps1 outside CI');
await writeFile('.env', [
  `SECRET_KEY=${secret()}`, `POSTGRES_PASSWORD=${secret()}`,
  `MINIO_ROOT_USER=${secret()}`, `MINIO_ROOT_PASSWORD=${secret()}`,
  'DEMO_MODE=true', 'COOKIE_SECURE=false',
  'ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000',
].join('\n') + '\n', { mode: 0o600 });
