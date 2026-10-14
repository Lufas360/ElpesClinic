// Pure helpers for the dev scripts, kept separate so they can be unit tested.
const WINDOWS_SHIMS = new Set(['npm', 'npx']);

/** Quote one argument for cmd.exe so spaces and metacharacters stay inside it. */
export function quoteForCmd(arg) {
  if (/^[\w@%+=:,./\\-]+$/.test(arg)) return arg;
  const escaped = arg.replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/, '$1$1');
  return `"${escaped}"`;
}

/**
 * How to spawn a tool. Executables (uv, docker, node) run without a shell everywhere, so
 * arguments pass through untouched. npm and npx are .cmd shims on Windows, which Node can only
 * start through cmd.exe, so their arguments are quoted for it.
 */
export function spawnSpec(command, args, platform = process.platform) {
  if (platform === 'win32' && WINDOWS_SHIMS.has(command)) {
    return { command: [command, ...args].map(quoteForCmd).join(' '), args: [], shell: true };
  }
  return { command, args, shell: false };
}

/** Fill the empty `NAME=` lines of .env.example with generated values; keep everything else. */
export function fillEnv(template, values) {
  return template
    .replace(/\r\n/g, '\n')
    .replace(/^([A-Z_]+)=$/gm, (line, name) => (name in values ? `${name}=${values[name]}` : line));
}
