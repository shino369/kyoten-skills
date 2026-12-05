# Testing reference

Examples use Vitest-style JavaScript; the ideas apply to any test framework.

## Behavior, not implementation

```javascript
// Bad: pinned to an internal call. Renaming chargeCard() breaks it; a wrong total does not.
test('checkout calls chargeCard', async () => {
  const spy = vi.spyOn(payments, 'chargeCard');
  await checkout(cart);
  expect(spy).toHaveBeenCalled();
});

// Good: asserts what the caller can see.
test('checkout confirms an order for a valid cart', async () => {
  const order = await checkout(cartWith({ price: 10 }), fakeGateway());
  expect(order).toMatchObject({ status: 'confirmed', total: 10 });
});
```

Signs a test is pinned to the implementation: it mocks your own modules, calls private helpers,
asserts call order or call counts of internal functions, or reads the database directly instead of
reading back through the interface.

```javascript
// Bad: checks storage behind the interface's back.
const row = await db.get('SELECT * FROM users WHERE name = ?', 'Ana');
expect(row).toBeDefined();

// Good: reads back through the interface.
const user = await createUser({ name: 'Ana' });
expect(await getUser(user.id)).toMatchObject({ name: 'Ana' });
```

## Tautological expected values

```javascript
// Bad: recomputes the answer the way the code does, so it can never disagree.
const items = [{ price: 10 }, { price: 5 }];
expect(total(items)).toBe(items.reduce((s, i) => s + i.price, 0));

// Good: the expected value is a known literal.
expect(total([{ price: 10 }, { price: 5 }])).toBe(15);
```

Also tautological: a snapshot accepted without reading it, a constant compared with itself, an
assertion on data the test built and never passed through the code.

## Failure paths

```javascript
// Assert the type or code callers branch on, not the wording.
await expect(loadConfig('missing.json')).rejects.toMatchObject({
  code: 'ENOENT',
});

// Pair "never happens" with the case where it would.
test('dedupe keeps one copy when the same id arrives twice', () => {
  expect(dedupe([{ id: 1 }, { id: 1 }])).toHaveLength(1);
});
```

## Mock only at system boundaries

Mock what you do not control: network, external services, the clock, randomness, and slow or
destructive I/O. Use real code for everything you own.

```javascript
// Hard to test: the client is created inside.
export async function sendInvoice(order) {
  const mail = new MailClient(process.env.MAIL_KEY);
  return mail.send(order.email, render(order));
}

// Easy to test: the boundary is a parameter.
export async function sendInvoice(order, mail) {
  return mail.send(order.email, render(order));
}

test('sendInvoice mails the rendered invoice to the customer', async () => {
  const sent = [];
  await sendInvoice(order, {
    send: async (to, body) => sent.push({ to, body }),
  });
  expect(sent).toEqual([
    { to: 'ana@example.com', body: expect.stringContaining('Total: 10') },
  ]);
});
```

Give each external operation its own function (`getUser`, `createOrder`) rather than one generic
`request(path, options)`. Each fake then returns one shape, with no branching inside the fake.

## Making the clock and randomness deterministic

```javascript
vi.useFakeTimers();
try {
  vi.setSystemTime(new Date('2026-01-15T09:00:00Z'));
  // ... act and assert ...
} finally {
  vi.useRealTimers();
}
```

Pass a seed or a random function into code that shuffles or samples, so a test can fix it.
