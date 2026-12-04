/**
 * Process checks before any kill: a recorded pid is killed only when it is
 * still the process we started (design §4, §9).
 */
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';

/**
 * Whether `pid` is alive and its command line contains one of `names`. Windows reads it
 * through CIM, since the image name of say.js is only node.exe.
 *
 * @param {number} pid
 * @param {string[]} names
 * @param {NodeJS.Platform} [platform]
 * @param {typeof spawnSync} [spawn]
 */
export function isOurProcess(pid, names, platform = process.platform, spawn = spawnSync) {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  const [cmd, args] =
    platform === 'win32'
      ? [
          'powershell.exe',
          ['-NoProfile', '-NonInteractive', '-Command', `(Get-CimInstance Win32_Process -Filter 'ProcessId=${pid}').CommandLine`],
        ]
      : ['ps', ['-o', 'command=', '-p', String(pid)]];
  // Windows PowerShell 5.1 can take over a second to start.
  const timeout = platform === 'win32' ? 5000 : 2000;
  const result = spawn(cmd, args, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], windowsHide: true, timeout });
  if (result.status !== 0) return false;
  const out = String(result.stdout ?? '');
  return names.some((name) => out.includes(name));
}

/**
 * Kill the processes recorded in a pid file ({ pid, player? }) that are still
 * ours, then remove the file.
 *
 * @param {string} file
 * @param {{ say: string[], player?: string[] }} names
 * @param {{ fs?: Pick<typeof fs, 'readFileSync' | 'rmSync'>, kill?: (pid: number) => void, ours?: (pid: number, names: string[]) => boolean }} [deps]
 */
export function stopRecorded(file, names, deps = {}) {
  const files = deps.fs ?? fs;
  const kill = deps.kill ?? ((pid) => process.kill(pid));
  const ours = deps.ours ?? ((pid, n) => isOurProcess(pid, n));
  let record;
  try {
    record = JSON.parse(String(files.readFileSync(file, 'utf8')));
  } catch {
    return;
  }
  for (const [pid, list] of [
    [record?.player, names.player],
    [record?.pid, names.say],
  ]) {
    if (typeof pid === 'number' && list && ours(pid, list)) {
      try {
        kill(pid);
      } catch {
        // already gone
      }
    }
  }
  files.rmSync(file, { force: true });
}
