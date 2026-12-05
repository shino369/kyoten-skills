# Testing reference

Snippets below use Vitest syntax in JavaScript, though the patterns transfer to any test runner.

## Test observable behavior, not internals

```javascript
// Weak: coupled to an internal helper. Renaming billCustomer() breaks it, yet a wrong amount passes.
test('submitOrder invokes billCustomer', async () => {
  const spy = vi.spyOn(billing, 'billCustomer');
  await submitOrder(basket);
  expect(spy).toHaveBeenCalled();
});

// Strong: verifies the outcome exposed to callers.
test('submitOrder finalizes a valid basket', async () => {
  const receipt = await submitOrder(
    basketWith({ amount: 25 }),
    stubProcessor()
  );
  expect(receipt).toMatchObject({ state: 'paid', total: 25 });
});
```

Typical signs of implementation coupling include mocking internal modules, invoking unexported
helpers directly, checking exact internal call counts or ordering, and querying raw storage tables
instead of reading back through the public API.

```javascript
// Weak: inspects backing storage directly instead of the API contract.
const record = await store.get(
  'SELECT * FROM accounts WHERE email = ?',
  'lin@example.com'
);
expect(record).toBeDefined();

// Strong: round-trips through the exposed interface.
const account = await registerAccount({ email: 'lin@example.com' });
expect(await findAccount(account.id)).toMatchObject({
  email: 'lin@example.com',
});
```

## Avoid circular expected values

```javascript
// Weak: mirrors the production formula, so bugs in both cancel out.
const lines = [{ cost: 12 }, { cost: 8 }];
expect(sumCost(lines)).toBe(lines.reduce((acc, row) => acc + row.cost, 0));

// Strong: hard-codes the independently known answer.
expect(sumCost([{ cost: 12 }, { cost: 8 }])).toBe(20);
```

Other circular checks to avoid: rubber-stamping unread snapshots, comparing a constant against
itself, or asserting properties of an object the test constructed without ever running it through
production code.

## Covering error and edge paths

```javascript
// Verify the machine-readable error code callers inspect, not free-form text.
await expect(readSettings('absent.json')).rejects.toMatchObject({
  code: 'ENOENT',
});

// Exercise invariants you claim should hold under duplicate or malformed inputs.
test('uniqueById collapses duplicate entries with the same id', () => {
  expect(uniqueById([{ id: 7 }, { id: 7 }])).toHaveLength(1);
});
```

## Inject external boundaries instead of patching modules

Limit fakes to dependencies outside your control: remote HTTP services, third-party SDKs, system
time, randomness, and expensive or destructive I/O. Run real code for everything inside the repo.

```javascript
// Awkward to test: instantiates the transport internally.
export async function dispatchNotice(ticket) {
  const sender = new SmtpSender(process.env.SMTP_TOKEN);
  return sender.deliver(ticket.recipient, formatNotice(ticket));
}

// Clean to test: accepts the boundary as an argument.
export async function dispatchNotice(ticket, sender) {
  return sender.deliver(ticket.recipient, formatNotice(ticket));
}

test('dispatchNotice sends formatted text to the ticket recipient', async () => {
  const outbox = [];
  await dispatchNotice(ticket, {
    deliver: async (address, text) => outbox.push({ address, text }),
  });
  expect(outbox).toEqual([
    { address: 'lin@example.com', text: expect.stringContaining('Amount: 25') },
  ]);
});
```

Prefer narrow operation-specific ports (`fetchProfile`, `saveInvoice`) over a catch-all
`callApi(route, payload)` wrapper so each test double returns one straightforward shape without
conditional routing logic.

## Controlling time and randomness

```javascript
vi.useFakeTimers();
try {
  vi.setSystemTime(new Date('2026-03-20T12:00:00Z'));
  // ... run code under test and assert ...
} finally {
  vi.useRealTimers();
}
```

Accept an optional seed or PRNG callback in shuffling or sampling utilities so tests stay
reproducible.
