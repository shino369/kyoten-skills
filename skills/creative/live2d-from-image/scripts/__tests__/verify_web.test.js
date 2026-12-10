/**
 * Tests for verify_web.mjs (100% statement/branch/function/line coverage).
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import {
  MIME_TYPES,
  getErrorMessage,
  escapeRegExp,
  resolveSafeFilePath,
  createStaticServer,
  parseArgs,
  isMainModule,
  verifyWebViewer,
  main,
} from '../verify_web.mjs';

function makeTempWebDir() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'live2d-web-test-'));
  fs.writeFileSync(
    path.join(dir, 'index.html'),
    '<html><body>ok</body></html>'
  );
  fs.writeFileSync(path.join(dir, 'p2l.js'), 'export const x = 1;');
  fs.writeFileSync(path.join(dir, 'data.bin'), Buffer.from([1, 2, 3]));
  fs.mkdirSync(path.join(dir, 'subdir'));
  return dir;
}

function makeFakePlaywright({
  consoleErrors = [],
  pageErrors = [],
  errText = '',
  exprOptions = ['', 'exp_smile'],
  toggleLabels = ['Headdress OFF', 'Sketchbook'],
  activeToggles = ['Headdress OFF'],
  sliderIds = [],
  autoMotion = 'on',
} = {}) {
  const actions = [];
  const listeners = {};
  const page = {
    on(event, fn) {
      listeners[event] = fn;
    },
    async goto(url, opts) {
      actions.push(['goto', url, opts]);
      for (const txt of consoleErrors) {
        listeners.console?.({ type: () => 'error', text: () => txt });
      }
      listeners.console?.({ type: () => 'log', text: () => 'ignored info' });
      for (const err of pageErrors) {
        listeners.pageerror?.(err);
      }
    },
    async waitForFunction(fn, opts) {
      actions.push(['waitForFunction', typeof fn, opts]);
    },
    async waitForTimeout(ms) {
      actions.push(['waitForTimeout', ms]);
    },
    async $$eval(selector, fn, arg) {
      actions.push(['$$eval', selector]);
      if (selector === '#expression option') {
        return fn(exprOptions.map((value) => ({ value })));
      }
      if (selector === '#auto-motion') {
        if (autoMotion === 'missing') return fn([]);
        return fn([
          {
            checked: autoMotion === 'on',
            click() {
              this.checked = !this.checked;
              actions.push(['auto-motion', this.checked]);
            },
          },
        ]);
      }
      if (selector.startsWith('#params input')) {
        const id = selector.match(/data-param="([^"]+)"/)[1];
        const els = sliderIds.includes(id)
          ? [
              {
                value: '',
                dispatchEvent(e) {
                  actions.push(['slider', id, this.value, e.type, e.bubbles]);
                },
              },
            ]
          : [];
        return fn(els, arg);
      }
      const fakeBtns = toggleLabels.map((textContent) => ({
        textContent,
        getAttribute: (k) =>
          k === 'aria-pressed' && activeToggles.includes(textContent)
            ? 'true'
            : 'false',
      }));
      return fn(fakeBtns);
    },
    async selectOption(selector, value, opts) {
      actions.push(['selectOption', selector, value, opts]);
    },
    locator(selector, opts) {
      return {
        first() {
          return {
            async click(clickOpts) {
              actions.push(['locator.click', selector, opts, clickOpts]);
            },
          };
        },
      };
    },
    mouse: {
      async move(x, y) {
        actions.push(['mouse.move', x, y]);
      },
    },
    async textContent(selector) {
      actions.push(['textContent', selector]);
      return errText;
    },
    async screenshot(opts) {
      actions.push(['screenshot', opts.path]);
    },
    async evaluate(fn, arg) {
      actions.push(['evaluate', arg]);
      return fn(arg);
    },
  };
  let closed = false;
  const browser = {
    async newPage(opts) {
      actions.push(['newPage', opts]);
      return page;
    },
    async close() {
      closed = true;
    },
  };
  const chromium = {
    async launch(opts) {
      actions.push(['launch', opts]);
      return browser;
    },
  };
  return {
    actions,
    isClosed: () => closed,
    loadPlaywright: async () => ({ chromium }),
  };
}

const SCRIPTS_DIR = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  '..'
);

/**
 * Run `live2d_pipeline.py patch-web` with `cfg`; return the HTML and its module script.
 * @param {string} dir
 * @param {object} cfg
 */
function patchViewer(dir, cfg) {
  const cfgPath = path.join(dir, 'web_ui.json');
  const htmlPath = path.join(dir, 'index.html');
  fs.writeFileSync(cfgPath, JSON.stringify(cfg));
  execFileSync(
    'uv',
    [
      'run',
      '--quiet',
      '--python',
      '3.12',
      '--with',
      'pillow',
      '--with',
      'numpy',
      '--with',
      'scipy',
      'python',
      '-I',
      path.join(SCRIPTS_DIR, 'live2d_pipeline.py'),
      'patch-web',
      htmlPath,
      '--config',
      cfgPath,
    ],
    { stdio: 'pipe' }
  );
  const htmlText = fs.readFileSync(htmlPath, 'utf8');
  const match = htmlText.match(/<script type="module">([\s\S]*?)<\/script>/);
  return { htmlText, script: match ? match[1] : null };
}

/** A minimal element with only what the generated viewer touches. */
function makeEl(tag) {
  const attrs = {};
  return {
    tag,
    options: [],
    children: [],
    textContent: '',
    value: '',
    hidden: false,
    dataset: {},
    add(opt) {
      this.options.push(opt);
    },
    appendChild(ch) {
      this.children.push(ch);
    },
    setAttribute(k, v) {
      attrs[k] = String(v);
    },
    getAttribute(k) {
      return attrs[k];
    },
    getBoundingClientRect() {
      return { left: 0, top: 0, width: 100, height: 100 };
    },
  };
}

const VIEWER_IDS = [
  'stage',
  'clip',
  'expression',
  'toggles',
  'mouth',
  'advanced-label',
  'advanced',
  'hit',
  'error',
  'params-btn',
  'params',
  'auto-motion',
  'params-reset',
  'physics-reset',
  'params-copy',
  'params-json',
  'params-groups',
];
// Elements the generated HTML marks `hidden`
const HIDDEN_IDS = new Set(['params', 'params-btn', 'advanced-label']);

/**
 * Execute the viewer module against a stub p2l.js and a minimal DOM.
 * Call `restore()` when done: handlers may read the globals later.
 * @param {string} dir
 * @param {string} script
 * @param {string} stubSource
 */
async function runViewer(dir, script, stubSource) {
  fs.writeFileSync(path.join(dir, 'p2l.js'), stubSource);
  const entry = path.join(dir, 'viewer_module.mjs');
  fs.writeFileSync(entry, script);
  const byId = Object.fromEntries(
    VIEWER_IDS.map((id) => [id, { ...makeEl(id), hidden: HIDDEN_IDS.has(id) }])
  );
  const doc = {
    documentElement: { dataset: {} },
    getElementById: (id) => byId[id],
    createElement: (tag) => makeEl(tag),
  };
  const saved = {
    document: globalThis.document,
    Option: globalThis.Option,
    location: globalThis.location,
  };
  const restore = () => {
    Object.assign(globalThis, saved);
    delete globalThis.p2lPlayer;
  };
  globalThis.document = doc;
  globalThis.Option = function Option(text, value) {
    return { text, value };
  };
  globalThis.location = { protocol: 'http:' };
  try {
    await import(`${pathToFileURL(entry).href}?t=${Date.now()}`);
    const stub = await import(pathToFileURL(path.join(dir, 'p2l.js')).href);
    return { byId, doc, stub, restore };
  } catch (error) {
    restore();
    throw error;
  }
}

function makeViewerDir(prefix) {
  // realpath: on macOS os.tmpdir() is under the /var -> /private/var symlink, and the viewer's
  // relative ./p2l.js import would otherwise load as a second module instance.
  return fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), prefix)));
}

describe('verify_web', () => {
  const tempDirs = [];

  afterEach(() => {
    while (tempDirs.length > 0) {
      fs.rmSync(tempDirs.pop(), { recursive: true, force: true });
    }
    vi.restoreAllMocks();
  });

  test('getErrorMessage and escapeRegExp format inputs safely', () => {
    expect(getErrorMessage(new Error('fail'))).toBe('fail');
    expect(getErrorMessage(42)).toBe('42');
    expect(escapeRegExp('Book (v1.0)+?')).toBe('Book \\(v1\\.0\\)\\+\\?');
  });

  test('isMainModule resolves symlinks/junctions and handles edge cases', () => {
    const dir = makeTempWebDir();
    tempDirs.push(dir);
    const realFile = path.join(dir, 'p2l.js');
    const url = pathToFileURL(realFile).href;

    expect(isMainModule(url, realFile)).toBe(true);
    expect(isMainModule('https://example.com/a.js', realFile)).toBe(false);
    expect(isMainModule(url, '')).toBe(false);
    expect(isMainModule(url, path.join(dir, 'missing.js'))).toBe(false);

    // Linked directory (junction on Windows, symlink on POSIX) must still match realpath
    const linkedDir = path.join(os.tmpdir(), `live2d-link-${Date.now()}`);
    fs.symlinkSync(
      dir,
      linkedDir,
      process.platform === 'win32' ? 'junction' : 'dir'
    );
    try {
      expect(isMainModule(url, path.join(linkedDir, 'p2l.js'))).toBe(true);
    } finally {
      fs.rmSync(linkedDir, { recursive: true, force: true });
    }
  });

  test('resolveSafeFilePath resolves valid files and blocks traversal', () => {
    const dir = makeTempWebDir();
    tempDirs.push(dir);

    expect(resolveSafeFilePath(dir, '/')).toBe(path.join(dir, 'index.html'));
    expect(resolveSafeFilePath(dir, '')).toBe(path.join(dir, 'index.html'));
    expect(resolveSafeFilePath(dir, '/p2l.js?v=1')).toBe(
      path.join(dir, 'p2l.js')
    );
    expect(resolveSafeFilePath(dir, '/..foo.js')).toBe(
      path.join(dir, '..foo.js')
    );
    expect(resolveSafeFilePath(dir, '/../secret.txt')).toBeNull();
    expect(resolveSafeFilePath(dir, '/%E0%A4%A')).toBeNull();
    // Root path with trailing separator (e.g. filesystem root)
    expect(resolveSafeFilePath(path.parse(dir).root, '/index.html')).toBe(
      path.join(path.parse(dir).root, 'index.html')
    );
  });

  test('createStaticServer serves files, MIME types, 403 and 404', async () => {
    const dir = makeTempWebDir();
    tempDirs.push(dir);

    const server = createStaticServer(dir);
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    const { port } = /** @type {import('node:net').AddressInfo} */ (
      server.address()
    );
    const base = `http://127.0.0.1:${port}`;

    try {
      const r1 = await fetch(`${base}/`);
      expect(r1.status).toBe(200);
      expect(r1.headers.get('content-type')).toBe(MIME_TYPES['.html']);

      const r2 = await fetch(`${base}/p2l.js`);
      expect(r2.status).toBe(200);
      expect(r2.headers.get('content-type')).toBe(MIME_TYPES['.js']);

      const r3 = await fetch(`${base}/data.bin`);
      expect(r3.status).toBe(200);
      expect(r3.headers.get('content-type')).toBe('application/octet-stream');

      const r4 = await fetch(`${base}/missing.js`);
      expect(r4.status).toBe(404);

      const r5 = await fetch(`${base}/subdir`);
      expect(r5.status).toBe(404);

      // Raw HTTP request so client URL normalization does not strip %2e%2e
      const status403 = await new Promise((resolve, reject) => {
        http
          .get(
            { hostname: '127.0.0.1', port, path: '/%2e%2e/outside' },
            (res) => {
              res.resume();
              resolve(res.statusCode);
            }
          )
          .on('error', reject);
      });
      expect(status403).toBe(403);
    } finally {
      await new Promise((resolve) => server.close(resolve));
    }
  });

  test('parseArgs parses flags and rejects invalid input', () => {
    const parsed = parseArgs([
      '--dir',
      './web',
      '--expression',
      'exp_cry',
      '--toggle',
      'Headdress OFF',
      '--toggle',
      'Sketchbook',
      '--screenshot',
      'out.png',
      '--channel',
      'chrome',
      '--timeout',
      '8000',
      '--slider',
      'ParamAngleX=-12.5',
      '--slider',
      'ParamOutfit=1',
      '--json',
    ]);
    expect(parsed).toEqual({
      dir: './web',
      expression: 'exp_cry',
      toggles: ['Headdress OFF', 'Sketchbook'],
      sliders: [
        { id: 'ParamAngleX', value: -12.5 },
        { id: 'ParamOutfit', value: 1 },
      ],
      screenshot: 'out.png',
      channel: 'chrome',
      timeout: 8000,
      json: true,
    });
    for (const bad of [
      'ParamX',
      'ParamX=',
      'ParamX=abc',
      '9X=1',
      'Param X=1',
    ]) {
      expect(() => parseArgs(['--dir', './web', '--slider', bad])).toThrow(
        '--slider'
      );
    }

    expect(() => parseArgs([])).toThrow('--dir');
    expect(() => parseArgs(['--dir'])).toThrow('Missing value');
    expect(() => parseArgs(['--dir', './web', '--timeout', '0'])).toThrow(
      'positive'
    );
    expect(() => parseArgs(['--dir', './web', '--unknown'])).toThrow('Unknown');
  });

  test('verifyWebViewer runs happy path, toggles, screenshot, and error paths', async () => {
    const dir = makeTempWebDir();
    tempDirs.push(dir);

    const pw = makeFakePlaywright();
    const res = await verifyWebViewer(
      {
        dir,
        expression: 'exp_smile',
        toggles: ['Headdress OFF'],
        screenshot: path.join(dir, 'shot.png'),
        channel: 'chrome',
        timeout: 5000,
      },
      { loadPlaywright: pw.loadPlaywright }
    );
    expect(res.ok).toBe(true);
    expect(res.expressions).toEqual(['', 'exp_smile']);
    expect(res.activeToggles).toEqual(['Headdress OFF']);
    expect(res.missingToggles).toEqual([]);
    expect(res.errors).toEqual([]);
    expect(pw.isClosed()).toBe(true);
    // Exact RegExp match and explicit timeout passed to selectOption & click (r1-8, r2-1)
    const selectAction = pw.actions.find((a) => a[0] === 'selectOption');
    expect(selectAction[3]).toEqual({ timeout: 5000 });
    const clickAction = pw.actions.find((a) => a[0] === 'locator.click');
    expect(clickAction[1]).toBe('button.toggle-btn');
    expect(clickAction[2].hasText).toEqual(/^Headdress OFF$/);
    expect(clickAction[3]).toEqual({ timeout: 5000 });

    // When #error is already populated on load, skip selectOption/click and fail fast (r2-1)
    const pwLoadFail = makeFakePlaywright({
      consoleErrors: ['wasm failed'],
      errText: 'Runtime init failed',
      toggleLabels: [],
      activeToggles: [],
    });
    const resLoadFail = await verifyWebViewer(
      {
        dir,
        expression: 'exp_cry',
        toggles: ['Headdress OFF'],
        timeout: 2500,
      },
      { loadPlaywright: pwLoadFail.loadPlaywright }
    );
    expect(resLoadFail.ok).toBe(false);
    expect(resLoadFail.errorText).toBe('Runtime init failed');
    expect(resLoadFail.missingToggles).toEqual(['Headdress OFF']);
    expect(pwLoadFail.actions.some((a) => a[0] === 'selectOption')).toBe(false);
    expect(pwLoadFail.actions.some((a) => a[0] === 'locator.click')).toBe(
      false
    );

    // Requested toggle that fails to stay aria-pressed="true" must fail QA (r1-3)
    const pwUnpressed = makeFakePlaywright({ activeToggles: [] });
    const resUnpressed = await verifyWebViewer(
      { dir, toggles: ['Headdress OFF'] },
      { loadPlaywright: pwUnpressed.loadPlaywright }
    );
    expect(resUnpressed.ok).toBe(false);
    expect(resUnpressed.missingToggles).toEqual(['Headdress OFF']);

    // Failure from console error, pageerror, and #error text (without optional args)
    const pwErr = makeFakePlaywright({
      consoleErrors: ['webgl failed'],
      pageErrors: [new Error('boom')],
      errText: 'Load failed',
    });
    const resErr = await verifyWebViewer(
      { dir },
      { loadPlaywright: pwErr.loadPlaywright }
    );
    expect(resErr.ok).toBe(false);
    expect(resErr.errors).toEqual(['webgl failed', 'Error: boom']);
    expect(resErr.errorText).toBe('Load failed');
    expect(pwErr.isClosed()).toBe(true);

    // Non-existent directory and file-instead-of-directory
    await expect(
      verifyWebViewer(
        { dir: path.join(dir, 'nope') },
        { loadPlaywright: pw.loadPlaywright }
      )
    ).rejects.toThrow('Directory not found');
    await expect(
      verifyWebViewer(
        { dir: path.join(dir, 'index.html') },
        { loadPlaywright: pw.loadPlaywright }
      )
    ).rejects.toThrow('Directory not found');

    // Null #error textContent handled cleanly
    const pwNullErr = makeFakePlaywright({ errText: null });
    const resNull = await verifyWebViewer(
      { dir },
      { loadPlaywright: pwNullErr.loadPlaywright }
    );
    expect(resNull.ok).toBe(true);
    expect(resNull.errorText).toBe('');

    // Browser launch error still shuts down HTTP server cleanly
    await expect(
      verifyWebViewer(
        { dir },
        {
          loadPlaywright: async () => ({
            chromium: {
              launch: async () => {
                throw new Error('launch failed');
              },
            },
          }),
        }
      )
    ).rejects.toThrow('launch failed');
  });

  test('verifyWebViewer moves sliders and checks parameterValues after a frame', async () => {
    const dir = makeTempWebDir();
    tempDirs.push(dir);
    const pw = makeFakePlaywright({
      sliderIds: ['ParamAngleX', 'ParamEyeLOpen'],
    });
    globalThis.p2lPlayer = {
      parameters: ['ParamAngleX', 'ParamEyeLOpen'],
      parameterValues: () => [10.0004, 0],
    };
    try {
      const res = await verifyWebViewer(
        {
          dir,
          sliders: [
            { id: 'ParamAngleX', value: 10 },
            { id: 'ParamEyeLOpen', value: 0.5 },
            { id: 'ParamNope', value: 1 },
          ],
        },
        { loadPlaywright: pw.loadPlaywright }
      );

      expect(res.ok).toBe(false);
      expect(res.missingSliders).toEqual(['ParamNope']);
      expect(res.sliders).toEqual([
        { id: 'ParamAngleX', requested: 10, actual: 10.0004, ok: true },
        { id: 'ParamEyeLOpen', requested: 0.5, actual: 0, ok: false },
        { id: 'ParamNope', requested: 1, actual: null, ok: false },
      ]);
      expect(pw.actions).toContainEqual([
        'slider',
        'ParamAngleX',
        '10',
        'input',
        true,
      ]);
      // Gaze, blink and breathing would override held angle sliders: Auto motion goes off first
      expect(pw.actions).toContainEqual(['auto-motion', false]);
      expect(
        pw.actions.findIndex((a) => a[0] === 'auto-motion') <
          pw.actions.findIndex((a) => a[0] === 'slider')
      ).toBe(true);
      expect(
        pw.actions.findIndex((a) => a[0] === 'evaluate') >
          pw.actions.findIndex((a) => a[0] === 'mouse.move')
      ).toBe(true);

      const resOk = await verifyWebViewer(
        { dir, sliders: [{ id: 'ParamAngleX', value: 10 }] },
        {
          loadPlaywright: makeFakePlaywright({ sliderIds: ['ParamAngleX'] })
            .loadPlaywright,
        }
      );
      expect(resOk.ok).toBe(true);
      for (const autoMotion of ['off', 'missing']) {
        const pwAuto = makeFakePlaywright({
          sliderIds: ['ParamAngleX'],
          autoMotion,
        });
        const resAuto = await verifyWebViewer(
          { dir, sliders: [{ id: 'ParamAngleX', value: 10 }] },
          { loadPlaywright: pwAuto.loadPlaywright }
        );
        expect(resAuto.ok).toBe(true);
        expect(pwAuto.actions.some((a) => a[0] === 'auto-motion')).toBe(false);
      }
      const logs = [];
      const code = await main(['--dir', dir, '--slider', 'ParamAngleX=10'], {
        loadPlaywright: makeFakePlaywright({ sliderIds: ['ParamAngleX'] })
          .loadPlaywright,
        log: (m) => logs.push(m),
      });
      expect(code).toBe(0);
      expect(logs[0]).toContain('sliders=1/1');

      delete globalThis.p2lPlayer;
      const resNoPlayer = await verifyWebViewer(
        { dir, sliders: [{ id: 'ParamAngleX', value: 10 }] },
        {
          loadPlaywright: makeFakePlaywright({ sliderIds: ['ParamAngleX'] })
            .loadPlaywright,
        }
      );
      expect(resNoPlayer.ok).toBe(false);
      expect(resNoPlayer.sliders[0].actual).toBeNull();
    } finally {
      delete globalThis.p2lPlayer;
    }
  });

  test('main handles JSON output, human output, failed QA, and bad args', async () => {
    const dir = makeTempWebDir();
    tempDirs.push(dir);
    const logs = [];
    const errs = [];

    const pwOk = makeFakePlaywright();
    const code1 = await main(['--dir', dir, '--json'], {
      loadPlaywright: pwOk.loadPlaywright,
      log: (m) => logs.push(m),
      error: (m) => errs.push(m),
    });
    expect(code1).toBe(0);
    expect(JSON.parse(logs[0]).ok).toBe(true);

    // Human PASS using default console.log/console.error
    const logSpy = vi.spyOn(console, 'log').mockImplementation(() => {});
    const errSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const codePass = await main(['--dir', dir], {
      loadPlaywright: pwOk.loadPlaywright,
    });
    expect(codePass).toBe(0);
    expect(logSpy).toHaveBeenCalledWith(expect.stringContaining('PASS'));
    expect(logSpy).toHaveBeenCalledWith(expect.stringContaining('sliders=0/0'));

    const pwFail = makeFakePlaywright({ consoleErrors: ['bad'] });
    const code2 = await main(['--dir', dir], {
      loadPlaywright: pwFail.loadPlaywright,
      log: (m) => logs.push(m),
      error: (m) => errs.push(m),
    });
    expect(code2).toBe(1);
    expect(logs.some((l) => l.includes('FAIL'))).toBe(true);

    const code3 = await main([], {
      loadPlaywright: pwOk.loadPlaywright,
    });
    expect(code3).toBe(2);
    expect(errSpy).toHaveBeenCalledWith(expect.stringContaining('ERROR'));
  });

  test('patched viewer HTML drives stub P2LPlayer toggles, exclusive_group, and transitive requires (F8)', async () => {
    const dir = makeViewerDir('live2d-viewer-int-');
    tempDirs.push(dir);
    const { htmlText, script } = patchViewer(dir, {
      title: 'Stub <!--<script> Viewer',
      prop_expression_ids: ['exp_hat_off', 'exp_book'],
      toggles: [
        {
          id: 'hat_off',
          label: 'Headdress OFF',
          parameter: 'ParamHeaddress',
          on_value: 0,
          off_value: 1,
        },
        {
          id: 'book',
          label: 'Sketchbook',
          parameter: 'ParamArmPose',
          on_value: 3,
          off_value: 0,
          exclusive_group: 'arm',
        },
        {
          id: 'book_text',
          label: 'SketchText',
          parameter: 'ParamSketchText',
          on_value: 1,
          off_value: 0,
          requires: 'book',
        },
        {
          id: 'sheep',
          label: 'Sheep',
          parameter: 'ParamArmPose',
          on_value: 4,
          off_value: 0,
          exclusive_group: 'arm',
        },
      ],
    });

    // F11: inline JSON must escape HTML comment/script tokens
    expect(htmlText).not.toContain('<!--<script>');
    expect(script).not.toBeNull();

    const { byId, doc, stub, restore } = await runViewer(
      dir,
      script,
      `
export const calls = { params: [], exprs: [], clips: [], lookAt: [], lipSync: [], updated: 0 };
export let createdPlayer = null;
export class P2LPlayer {
  static async create() {
    createdPlayer = {
      clips: ['Idle'],
      expressions: ['exp_smile', 'exp_hat_off', 'exp_book'],
      advancedFeatures: 0,
      play(id) { calls.clips.push(id); },
      expression(id) { calls.exprs.push(id); },
      setParameter(k, v) { calls.params.push([k, v]); },
      update() { calls.updated += 1; },
      hitTest() { return null; },
      lipSync(v) { calls.lipSync.push(v); },
      lookAt(x, y) { calls.lookAt.push([x, y]); },
    };
    return createdPlayer;
  }
}
`
    );

    try {
      expect(doc.documentElement.dataset.p2lReady).toBe('1');
      expect(byId.error.textContent).toBe('');
      // Without web_ui.sliders the Parameters panel is never wired up
      expect(byId['params-btn'].hidden).toBe(true);
      expect(byId['params-btn'].onclick).toBeUndefined();
      expect(byId['params-groups'].children).toEqual([]);
      // prop_expression_ids filtered out of #expression dropdown
      expect(byId.expression.options.map((o) => o.value)).toEqual([
        'exp_smile',
      ]);

      const btnByLabel = Object.fromEntries(
        byId.toggles.children.map((b) => [b.textContent, b])
      );
      // Clicking SketchText transitively enables Sketchbook (requires)
      btnByLabel.SketchText.onclick();
      expect(btnByLabel.Sketchbook.getAttribute('aria-pressed')).toBe('true');
      expect(btnByLabel.SketchText.getAttribute('aria-pressed')).toBe('true');

      // Clicking Sheep turns off Sketchbook (exclusive_group) AND cascades off SketchText (requires)!
      btnByLabel.Sheep.onclick();
      expect(btnByLabel.Sheep.getAttribute('aria-pressed')).toBe('true');
      expect(btnByLabel.Sketchbook.getAttribute('aria-pressed')).toBe('false');
      expect(btnByLabel.SketchText.getAttribute('aria-pressed')).toBe('false');

      // player.update(dt) re-asserts parameter values every frame
      stub.calls.params.length = 0;
      stub.createdPlayer.update(1 / 60);
      expect(stub.calls.updated).toBe(1);
      expect(stub.calls.params).toContainEqual(['ParamArmPose', 4]);
      expect(stub.calls.params).toContainEqual(['ParamHeaddress', 1]);
      expect(stub.calls.params).toContainEqual(['ParamSketchText', 0]);
    } finally {
      restore();
    }
  }, 120_000);

  test('patched viewer slider panel holds, resets, copies, and drives behaviors', async () => {
    const dir = makeViewerDir('live2d-viewer-sliders-');
    tempDirs.push(dir);
    const { script } = patchViewer(dir, {
      sliders: { groups: { Outfit: ['ParamOutfit'] }, hide: ['ParamHidden'] },
      toggles: [
        {
          id: 'pop',
          label: 'Pop',
          parameter: 'ParamOutfit',
          on_value: 1,
          off_value: 0,
        },
      ],
    });

    const { byId, stub, restore } = await runViewer(
      dir,
      script,
      `
export const calls = { params: [], behaviors: [], resets: 0, lipSync: [], updated: 0 };
export let createdPlayer = null;
const RANGES = [
  { id: 'ParamAngleX', min: -30, max: 30, default: 0 },
  { id: 'ParamEyeLOpen', min: 0, max: 1, default: 1 },
  { id: 'ParamOutfit', min: 0, max: 1, default: 0 },
  { id: 'ParamHidden', min: 0, max: 1, default: 0 },
  { id: 'ParamBreath', min: 0, max: 1, default: 0 },
  { id: 'ParamHairFront', min: -1, max: 1, default: 0 },
];
export class P2LPlayer {
  static async create() {
    createdPlayer = {
      clips: [],
      expressions: [],
      advancedFeatures: 0,
      parameters: RANGES.map((r) => r.id),
      parameterRanges() { return RANGES.map((r) => ({ ...r })); },
      play() {},
      expression() {},
      setParameter(k, v) { calls.params.push([k, v]); },
      update() { calls.updated += 1; },
      hitTest() { return null; },
      lipSync(v) { calls.lipSync.push(v); },
      lookAt() {},
      behaviors(f) { calls.behaviors.push(f); },
      resetSimulation() { calls.resets += 1; },
    };
    return createdPlayer;
  }
}
`
    );

    try {
      expect(globalThis.p2lPlayer).toBe(stub.createdPlayer);
      const btn = byId['params-btn'];
      expect(btn.hidden).toBe(false);
      btn.onclick();
      expect(byId.params.hidden).toBe(false);
      expect(btn.getAttribute('aria-pressed')).toBe('true');
      btn.onclick();
      expect(byId.params.hidden).toBe(true);

      const sections = byId['params-groups'].children;
      expect(sections.map((f) => f.children[0].textContent)).toEqual([
        'Outfit',
        'Angle',
        'Eye',
        'Hair',
        'Other',
      ]);
      const sliders = Object.fromEntries(
        sections
          .flatMap((f) => f.children.slice(1))
          .map((label) => [label.children[1].dataset.param, label.children])
      );
      expect(Object.keys(sliders)).not.toContain('ParamHidden');
      const [, angle, angleOut] = sliders.ParamAngleX;
      expect([
        angle.type,
        angle.min,
        angle.max,
        angle.step,
        angle.value,
      ]).toEqual(['range', '-30', '30', 'any', '0']);

      angle.value = '12';
      angle.oninput();
      sliders.ParamOutfit[1].value = '1';
      sliders.ParamOutfit[1].oninput();
      expect(angleOut.textContent).toBe('12.00');
      stub.calls.params.length = 0;
      stub.createdPlayer.update(1 / 60);
      expect(stub.calls.params).toContainEqual(['ParamAngleX', 12]);
      // A held slider wins over the toggle that owns the same parameter
      const outfit = stub.calls.params.filter((p) => p[0] === 'ParamOutfit');
      expect(outfit.at(-1)).toEqual(['ParamOutfit', 1]);

      byId['params-copy'].onclick();
      expect(byId['params-json'].value).toBe(
        '{"ParamAngleX":12,"ParamOutfit":1}'
      );

      // A toggle click is the later write: it releases the held slider on its parameter only
      const pop = byId.toggles.children[0];
      pop.onclick();
      pop.onclick();
      stub.calls.params.length = 0;
      stub.createdPlayer.update(1 / 60);
      const outfitAfter = stub.calls.params.filter(
        (p) => p[0] === 'ParamOutfit'
      );
      expect(outfitAfter.at(-1)).toEqual(['ParamOutfit', 0]);
      expect(stub.calls.params).toContainEqual(['ParamAngleX', 12]);
      expect(sliders.ParamOutfit[1].value).toBe('0');
      expect(sliders.ParamOutfit[2].textContent).toBe('0.00');
      byId['params-copy'].onclick();
      expect(byId['params-json'].value).toBe('{"ParamAngleX":12}');

      byId['params-reset'].onclick();
      expect(angle.value).toBe('0');
      expect(angleOut.textContent).toBe('0.00');
      stub.calls.params.length = 0;
      stub.createdPlayer.update(1 / 60);
      expect(stub.calls.params.some((p) => p[0] === 'ParamAngleX')).toBe(false);

      byId['auto-motion'].onchange({ target: { checked: false } });
      byId.mouth.oninput({ target: { value: '0.5' } });
      byId['auto-motion'].onchange({ target: { checked: true } });
      byId.mouth.oninput({ target: { value: '0.25' } });
      expect(stub.calls.behaviors).toEqual([0, 8, 7]);
      expect(stub.calls.lipSync).toEqual([0.5, 0.25]);

      byId['physics-reset'].onclick();
      expect(stub.calls.resets).toBe(1);
    } finally {
      restore();
    }
  }, 120_000);
});
