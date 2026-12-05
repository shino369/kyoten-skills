import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, isAbsolute, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

// Guards what every installer and harness relies on: a SKILL.md whose name
// matches its folder, a description within the Agent Skills limit, no opt-out
// of model invocation (agents load these skills on their own), relative links
// that resolve, and a README row that points at the skill.

const skillsDir = fileURLToPath(new URL('..', import.meta.url));
const repoRoot = join(skillsDir, '..');
const readme = readFileSync(join(repoRoot, 'README.md'), 'utf8');

/** @returns {{ category: string, name: string, dir: string }[]} */
function listSkills() {
  return readdirSync(skillsDir, { withFileTypes: true })
    .filter((c) => c.isDirectory() && c.name !== '__tests__')
    .flatMap((c) =>
      readdirSync(join(skillsDir, c.name), { withFileTypes: true })
        .filter((s) => s.isDirectory() && s.name !== '__tests__')
        .map((s) => ({
          category: c.name,
          name: s.name,
          dir: join(skillsDir, c.name, s.name),
        }))
    );
}

/** Reads top-level `key: value` pairs, folding indented continuation lines. */
export function parseFrontmatter(text) {
  const match = /^---\n([\s\S]*?)\n---(?:\n|$)/.exec(
    text.replace(/\r\n/g, '\n')
  );
  if (!match) return null;
  /** @type {Record<string, string>} */
  const fields = {};
  let key = '';
  for (const line of match[1].split('\n')) {
    const pair = /^([A-Za-z][\w-]*):\s*(.*)$/.exec(line);
    if (pair) {
      key = pair[1];
      fields[key] = pair[2];
    } else if (key && /^\s+\S/.test(line)) {
      fields[key] += ` ${line.trim()}`;
    }
  }
  for (const [k, v] of Object.entries(fields)) {
    const value = v.trim();
    if (value.length >= 2 && value.startsWith("'") && value.endsWith("'")) {
      fields[k] = value.slice(1, -1).replace(/''/g, "'");
    } else if (
      value.length >= 2 &&
      value.startsWith('"') &&
      value.endsWith('"')
    ) {
      fields[k] = value.slice(1, -1).replace(/\\"/g, '"');
    } else {
      fields[k] = value;
    }
  }
  return fields;
}

/** @param {string} dir @returns {string[]} */
function markdownFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const full = join(dir, e.name);
    if (e.isDirectory()) return markdownFiles(full);
    return e.name.endsWith('.md') ? [full] : [];
  });
}

/** Relative link targets in Markdown, without anchors; code spans skipped. */
export function relativeLinks(markdown) {
  const prose = markdown
    .replace(/```[\s\S]*?```/g, '')
    .replace(/`[^`\n]*`/g, '');
  return [...prose.matchAll(/\]\(([^)\s]+)\)/g)]
    .map((m) => m[1])
    .filter((t) => !/^(https?:|mailto:|#)/.test(t))
    .map((t) => t.split('#')[0]);
}

/** Whether `target` (relative to `file`) stays inside `dir` and exists. */
export function resolvesInsideSkill(dir, file, target) {
  const resolved = resolve(dirname(file), target);
  const rel = relative(dir, resolved);
  const inside = !rel.startsWith('..') && !isAbsolute(rel);
  return inside && existsSync(resolved);
}

const skills = listSkills();

test('parseFrontmatter reads quoted, folded, and missing frontmatter', () => {
  expect(
    parseFrontmatter("---\nname: a\ndescription: 'it''s\n  long'\n---\n")
  ).toEqual({ name: 'a', description: "it's long" });
  expect(parseFrontmatter('---\ndescription: "say \\"hi\\""\n---\n')).toEqual({
    description: 'say "hi"',
  });
  expect(parseFrontmatter('# no frontmatter\n')).toBeNull();
});

test('relativeLinks skips URLs, anchors, and code', () => {
  expect(
    relativeLinks(
      '[a](references/a.md#x) [b](https://x.y) [c](#top) `[d](d.md)`\n```\n[e](e.md)\n```'
    )
  ).toEqual(['references/a.md']);
});

test('resolvesInsideSkill rejects links escaping the skill folder', () => {
  const skillDir = join(skillsDir, 'engineering', 'code-review');
  const skillMd = join(skillDir, 'SKILL.md');
  expect(resolvesInsideSkill(skillDir, skillMd, 'references/smells.md')).toBe(
    true
  );
  expect(resolvesInsideSkill(skillDir, skillMd, '../../../README.md')).toBe(
    false
  );
  expect(resolvesInsideSkill(skillDir, skillMd, 'references/missing.md')).toBe(
    false
  );
});

describe.each(skills)('$category/$name', ({ category, name, dir }) => {
  const skillMd = join(dir, 'SKILL.md');
  const text = existsSync(skillMd) ? readFileSync(skillMd, 'utf8') : '';
  const fields = parseFrontmatter(text) ?? {};

  test('has a SKILL.md whose name matches the folder', () => {
    expect(existsSync(skillMd)).toBe(true);
    expect(fields.name).toBe(name);
  });

  test('has a description of 1 to 1024 characters', () => {
    expect(fields.description?.length ?? 0).toBeGreaterThan(0);
    expect(fields.description.length).toBeLessThanOrEqual(1024);
  });

  test('stays model-invocable', () => {
    expect(fields['disable-model-invocation']?.toLowerCase()).not.toBe('true');
  });

  test('has relative links that resolve inside the skill folder', () => {
    const missing = markdownFiles(dir).flatMap((file) =>
      relativeLinks(readFileSync(file, 'utf8'))
        .filter((target) => !resolvesInsideSkill(dir, file, target))
        .map((target) => `${relative(repoRoot, file)} -> ${target}`)
    );
    expect(missing).toEqual([]);
  });

  test('is listed in README.md', () => {
    expect(readme).toContain(`(skills/${category}/${name}/SKILL.md)`);
  });
});
