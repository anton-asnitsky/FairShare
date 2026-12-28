# Performance test instructions

NFR12 is the only speed target: in the demo setup, replies without an AI model arrive within 5 seconds in 9 of 10 tries, and a proposal arrives within 30 seconds in 9 of 10 tries.

## Automated part

The whole-way tests check that the service itself answers each call in under 5 seconds, with a real NocoDB:

```bash
docker compose -f compose.test.yaml run --rm --build full pytest tests/u1/test_whole_way.py tests/u2/test_whole_way.py
```

They leave out Telegram, n8n and Gemini. So they do not prove NFR12.

## Live part

It is done together with the live test of piece 2, with the test bot and invented data.

1. Ten times: send a message or press a button whose reply needs no AI model, such as **Approve**, a price, **Confirm** or a wrong code. Note the seconds until the reply.
2. Ten times: send a clear new fault report as a resident. Note the seconds until the proposal reaches the committee head. Wait a few seconds between reports, because the free limit of Gemini is about 15 calls a minute.
3. Write both lists into `test-results.md`.

Passed: at least 9 of 10 within 5 seconds, and at least 9 of 10 within 30 seconds.
