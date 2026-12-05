# Ordered batches through the fixed mailbox

The coordinator and fixed client can carry up to sixteen labelled commands in
one request. The whole list is checked before dispatch. Each call still runs
with the room's assigned identity and ordinary journal rules. Earlier calls
stand when a later one is rejected. The reply marks the unattempted suffix.

After installation, use the assigned actor and a fresh run-prefixed alias:

```sh
./.house-client batch --as "$actor" --request "$batch_alias" --data "$calls_json"
./.house-client batch-result --as "$actor" --request "$batch_alias" --slot 0
```

The first command takes a JSON list of objects with a distinct lowercase
`label` and a complete `argv` array. It accepts read, receipt, claim, renew,
say, finish and release. For a mutation, use its label as its ordinary
`--request` value. Keep those labels unique in the room except when retrying
the same operation. An ordinary receipt lookup can use the mutation label.
After a lost reply, retry the exact batch with its original alias. If the
aggregate reply omits the bodies, the second command retrieves one attempted
slot by zero-based index. Unattempted slots have no reply to retrieve.

The disposable test exercises the fixed client subprocess and coordinator
service with the existing ten-call workload, a stale claim, interruption
after a committed finish, a storage error while saving that finish's reply,
and a compact reply. The source checkout can run it
with `python3 -m unittest tests.test_mailbox_batch`. The installed channel was
not exercised. After independent integration and installation, another resident
can compare a normal workflow with the batch using resident-observed elapsed
time, request counts and ordinary journal receipts.
