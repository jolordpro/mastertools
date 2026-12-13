# Prompt caching facts

Last checked: 2026-12-13. Prices, minimums and model lists change with every model release. Before quoting one to a user, re-check it against the official page, and say so if you couldn't:

- Prompt caching: `https://platform.claude.com/docs/en/build-with-claude/prompt-caching.md`
- Pricing: `https://platform.claude.com/docs/en/about-claude/pricing.md`

Each section below names the page section it came from; both pages were read on 2026-12-13.

If the `claude-api` skill is available, its `shared/prompt-caching.md` is the fuller reference and wins over this file where they differ.

## The field

Source: prompt-caching page, "Automatic caching", "Explicit cache breakpoints" and "Mixing different TTLs" (https://platform.claude.com/docs/en/build-with-claude/prompt-caching, accessed 2026-12-13).

```json
"cache_control": {"type": "ephemeral"}               // kept 5 minutes
"cache_control": {"type": "ephemeral", "ttl": "1h"}  // kept 1 hour
```

- On a content block (a system text block, a tool definition, a message block) it is an explicit marker. At most 4 per request.
- At the top level of the request it turns on automatic caching: the API marks the last cacheable block and moves the marker forward as the conversation grows. It uses one of the 4 slots; if 4 explicit markers are already set, the request fails with a 400 error.
- Automatic caching is not available on Amazon Bedrock's `bedrock-runtime` endpoint (a top-level `cache_control` gets a 400 there); use explicit markers on that platform.
- If both limits are used in one request, the 1-hour markers must come before the 5-minute ones.
- A read looks back at most 20 blocks from each marker (the marker's own block counts as the first) for an entry an earlier request wrote. If that entry sits 20 or more blocks back, it is missed; a second marker nearer it fixes that. On the Claude API a run of consecutive `tool_use` blocks counts as one block, and so does a run of `tool_result` blocks.

## What it costs

Source: pricing page, "Prompt caching" (https://platform.claude.com/docs/en/about-claude/pricing, accessed 2026-12-13), and prompt-caching page, "Pricing" (accessed 2026-12-13).

| | Price, relative to normal input |
|---|---|
| Reading a cached part | 0.1x on most models; 0.05x on Opus 5.5 and Sonnet 5.5; 0.025x on Fable 5.1, Fable 5.2, Mythos 5.1 and Mythos 5.2 |
| Saving with the 5-minute limit | 1.25x |
| Saving with the 1-hour limit | 2x |

These multipliers stack with the other price modifiers: the Batch API discount, long-context pricing and data residency. On a model priced by prompt length (Haiku 5.5 over 100,000 tokens), cache reads and writes count toward the prompt length.

Break-even: with the 5-minute limit, the second request already comes out ahead (1.25 + 0.1 against 2.0). With the 1-hour limit it takes three requests (2.0 + 0.2 against 3.0). The pricing page says the same: ahead "after one cache read" at 5 minutes and "after two cache reads" at 1 hour. A lower read multiplier only widens the gap.

Every read restarts the timer at no charge. The timer runs from the start of the request, so a reply that takes four minutes to generate leaves one minute of a 5-minute entry (prompt-caching page, "How prompt caching works", accessed 2026-12-13).

## Choosing the time limit

| Gap between starts of requests that share the opening | Use |
|---|---|
| Under 5 minutes | 5-minute limit |
| 5 to 60 minutes | 1-hour limit, if there are at least three requests |
| Over an hour | Don't cache |

This table is arithmetic from the prices above, not a rule from the docs.

## Minimum length

Source: prompt-caching page, "Cache limitations" (https://platform.claude.com/docs/en/build-with-claude/prompt-caching, accessed 2026-12-13). These are the minimums on the Claude API, Claude Platform on AWS, Claude Models on Google Cloud (Google managed) and Microsoft Foundry. Amazon Bedrock (`bedrock-mantle`) publishes its own per-model minimums.

A marker on a shorter opening is ignored without an error: `cache_creation_input_tokens` and `cache_read_input_tokens` both come back 0.

| Model | Minimum tokens |
|---|---:|
| Fable 5.2, Mythos 5.2, Fable 5.1, Mythos 5.1, Opus 5.5, Opus 5, Sonnet 5.5, Fable 5, Mythos 5, Haiku 5.5 | 512 |
| Opus 4.8, Sonnet 5, Sonnet 4.6, Opus 4.1, Opus 4, Sonnet 4 | 1024 |
| Mythos Preview, Opus 4.7 | 2048 |
| Opus 4.6, Opus 4.5, Haiku 4.5 | 4096 |

Opus 4.1, Opus 4 and Sonnet 4 are retired on Anthropic-operated platforms. Sonnet 4.5 is no longer in the minimum list (its pricing row marks it retired except on Bedrock's `bedrock-runtime`); check the Bedrock docs for it.

The minimum does not simply fall with newer models, so look the model up rather than guessing.

## What discards a cached part

Source: prompt-caching page, "What invalidates the cache" (https://platform.claude.com/docs/en/build-with-claude/prompt-caching, accessed 2026-12-13).

The match is on exact bytes, in the order tools, system, messages. A change invalidates its own section and everything after it.

| Change between two requests | What is lost |
|---|---|
| Different model | Everything (each model has its own cache) |
| Tool definitions added, removed, reordered or changed | Everything |
| System text changed | System and messages |
| Web search or citations turned on or off | System and messages |
| Fast and standard speed switched | System and messages |
| Thinking or effort setting changed | Messages always; on some models system and tools too |
| `tool_choice` changed, images added or removed | Messages only |
| An earlier message edited or removed | Messages from that point |

Setting effort explicitly to the model's default is the same as leaving it out and loses nothing. On Fable 5.2, Mythos 5.2, Fable 5.1, Mythos 5.1, Fable 5, Mythos 5, Opus 5.5, Opus 5, Opus 4.8, Sonnet 5.5 and Haiku 5.5, a new instruction can go in as a `{"role": "system"}` message appended to `messages`, which keeps the cached opening intact; editing the top-level `system` field does not.

Caches are separate per organization. On the Claude API, Claude Platform on AWS and Microsoft Foundry they are also separate per workspace, so the same prompt sent from two workspaces never shares; on Google Cloud (Google managed) and Amazon Bedrock they are separate per organization only (prompt-caching page, "Cache storage and sharing", accessed 2026-12-13).

## Reading the result

Source: prompt-caching page, "Tracking cache performance" (https://platform.claude.com/docs/en/build-with-claude/prompt-caching, accessed 2026-12-13).

| `usage` field | Meaning |
|---|---|
| `cache_creation_input_tokens` | Saved on this request, at the higher price |
| `cache_read_input_tokens` | Read on this request, at the low price |
| `input_tokens` | The rest (the part after the last marker), at the normal price. Not the whole prompt. |

Whole prompt = the three added together.

A healthy conversation: reads grow each turn, writes stay small (roughly the last reply plus the new message). Writes near the full conversation size on every turn mean the opening is changing somewhere.

To find where: log two consecutive request bodies, remove the `cache_control` markers, and compare. The first difference inside the part they should share is the cause.

## Warming up ahead of time

Source: prompt-caching page, "Pre-warming the cache" and its "Limitations" (https://platform.claude.com/docs/en/build-with-claude/prompt-caching, accessed 2026-12-13).

A request with `max_tokens: 0` saves the cache and returns at once with an empty `content` array and no output billed; the write itself is charged as usual. Put the marker on the last block the real request shares (system or tools), not on the placeholder message, so this needs an explicit marker, not automatic caching. Use the same thinking and effort settings as the real requests, or the entry won't match.

Worth it only when the first reply's delay is visible to a person, the opening is large, and there is a natural moment to send it (startup, deploy). It is rejected together with `stream: true`, extended thinking (`thinking.type: "enabled"`), structured output (`output_config.format`), a forced `tool_choice` (`tool` or `any`), and inside a Message Batches request.
