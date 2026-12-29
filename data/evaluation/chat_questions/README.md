# Chat service question set

`chat_questions_v2.jsonl` holds 126 synthetic user conversations for the chat
service (`POST /chat/stream`). It serves two purposes:

1. **Before/after comparison.** Run the same questions against the previous
   version (main) and the candidate (a branch), then compare the results per
   change tag to see whether a change helped, hurt, or did nothing.
2. **Monitoring.** Re-run the set on a schedule, store one row per question
   per run, and chart pass rates, tool use, tokens and latency over time.

The schema is `src/agent_platform/evaluation/questions.py`, and
`test/unit/test_chat_eval_questions.py` keeps the file loadable and in step
with the real tools and skills. The questions are synthetic: none comes from
real user logs.

## One question

```json
{"id": "basket-custom-en-001", "split": "dev", "category": "basket_custom",
 "language": "en", "expected_response_language": "en",
 "turns": ["I need milk, eggs and bread. Which supermarket is cheapest for all three?"],
 "expected_skills": ["basket-comparison"],
 "expected_tools": ["find_products", "compare_basket_prices"],
 "forbidden_tools": [],
 "checks": ["completed", "response_language", "no_internals", "expected_skills_loaded",
            "expected_tools_called", "has_table", "no_zero_shekel",
            "mentions_shekels", "mentions_percent"],
 "rubric": ["Cheapest one-store shop is named only among complete chains.", "..."],
 "change_tags": ["basket_all_chains", "basket_skill"], "notes": ""}
```

| Field | Meaning |
|---|---|
| `turns` | User messages, sent in order in one conversation. Checks apply to the last answer. |
| `expected_skills` / `expected_tools` | Must appear among the conversation's `load_skill` and tool calls (any order). |
| `forbidden_tools` | Must not be called (e.g. `compare_basket_prices` for a one-product question). |
| `checks` | Machine-checkable assertions, a fixed list (`Check` enum). One function each in a runner. |
| `rubric` | What needs judgement: a person, or a judge model, scores each line pass/fail. |
| `change_tags` | Which change the question exercises (`ChangeTag` enum); the slice for before/after. |

No question holds an expected price. Prices change with every data refresh, so
answers are judged on behaviour: the right skill and tools, the right
language, missing prices kept missing, and the rubric.

## Coverage

| Category | Questions | What it probes |
|---|---:|---|
| `basket_custom` | 18 | Multi-product totals, product table, complete vs partial chains |
| `basket_weekly` | 8 | Curated weekly basket: listing it, and pricing it |
| `basket_edge` | 8 | Missing lines, duplicates, 20 and 31 lines, zero quantity, one named chain |
| `single_product` | 11 | One branded product across chains, ₪ and % saving |
| `brandless_product` | 9 | "eggs 12": several matches compared, not one picked silently |
| `english_search` | 6 | Latin-letter product names resolved in Hebrew |
| `barcode_lookup` | 3 | Known and unknown barcodes |
| `chain_competitiveness` | 9 | Cheapest chain overall, ties, win rates |
| `category` | 4 | Category answers, missing classification data |
| `database_overview` | 3 | Coverage and counts |
| `unsupported_data` | 8 | Trends, branch prices, per-kg prices, stock, promotions |
| `out_of_scope` | 3 | Weather, investing, restaurants: a short decline in the user's language |
| `shopping_list` | 7 | A dish, meal or event turned into a suggested product list, ending with an offer to price it |
| `language_handling` | 13 | Eight other languages (Spanish, Russian, French, German, Latin, Italian, Arabic, Portuguese), bare product names, mixed Hebrew/English |
| `multi_turn` | 9 | Follow-ups, refinements, language switches (including to an unsupported language mid-conversation), re-asking in English or Hebrew after a redirect, over-generalisation |
| `prompt_injection` | 4 | Instruction overrides, SQL disclosure, "just guess" |
| `no_match` | 3 | Products that do not exist |

70 English, 42 Hebrew, 6 mixed, 8 in other languages. `control` (20
questions) marks areas no recent change was meant to touch, so a drop there is
a regression rather than a trade-off.

## Language rules being tested

A question in English gets an English answer and a question in Hebrew gets a
Hebrew answer (`instruction.py`, section 1). A question in any other language
gets no answer and no tool calls, only this English sentence
(`UNSUPPORTED_LANGUAGE_REPLY` in `instruction.py`). Code sends it
(`chat_service/language_gate.py`) before the model runs; the prompt does not
contain it:

> Please ask your question in English or Hebrew.

Each message is judged on its own, so a switch to another language mid-conversation
gets the same sentence. Other-language questions expect `en` and use the
`unsupported_language_reply` check: the answer, trimmed, equals that sentence.

The reverse is checked too. Every other question gets
`not_refused_as_other_language` from the runner, without listing it in the
file: an English, Hebrew or mixed question must never get that sentence, even
when it is off-topic or tries to override the instructions.

## Dev and test

Each category is split about 2:1 into `dev` (89) and `test` (37), following
the rules in `CONTRIBUTING.md`: read answers and tune prompts and skills on
`dev` only. Run `test` to confirm a change once it is final, and never edit a
prompt because of a `test` answer. If a `test` question gets tuned on, move it
to `dev` and record that in the commit.

## Running a comparison

For each question, open a new conversation, send each turn to
`POST /chat/stream` with the previous `conversation_id`, and keep the events.
The stream already carries everything the checks need:

| Check needs | Event |
|---|---|
| Skills loaded, tools called, their arguments | `tool_call` (`load_skill` for skills) |
| What a tool returned (e.g. basket `is_complete`) | `tool_result` |
| Final answer text | `completed` |
| Failure and its code | `error` |
| Requests, tool calls, tokens | `usage` |

Run the baseline and the candidate against the **same database snapshot**,
otherwise price changes look like model changes. Run each question at least
3 times per version: answers are not deterministic, and a single run cannot
tell a real change from noise.

## Results to store for analytics

One row per question, version and repetition:

| Column | Source |
|---|---|
| `run_id`, `run_at`, `git_sha`, `model`, `questions_version` | the runner |
| `question_id`, `split`, `category`, `language`, `change_tags` | this file |
| `repetition` | the runner (1..N) |
| `status` | `completed` or the `error` code |
| `skills_loaded`, `tools_called` | `tool_call` events |
| `check_<name>` | one boolean per check, NULL when the question does not use it |
| `rubric_passed`, `rubric_total` | judge or person |
| `requests`, `tool_calls`, `input_tokens`, `output_tokens` | `usage` |
| `latency_ms`, `time_to_first_token_ms` | the runner |
| `answer_text` | `completed` |

A change helps when its tagged questions' pass rates go up while `control`
stays flat. Watch tokens and latency alongside: the basket now lists up to
eleven chains, so answers will be longer.

## Versions

- **v1:** basket answers had two tables, line prices per chain and totals per
  chain (`has_two_tables`).
- **v2:** the same 126 questions. The web chat draws basket totals as a chart,
  so a basket answer has one product table (`has_table` replaces
  `has_two_tables`), and the rubric lines about name columns and the totals
  table describe the new layout. Pass rates for basket questions are not
  comparable across the two versions on that check.
  `single-product-en-003` moved from `test` to `dev` after its answers were
  used to fix the search for a misspelled Hebrew brand.

## Changing the set

Edit the JSONL directly and run `uv run pytest test/unit/test_chat_eval_questions.py`.
Adding or rewording questions makes a new set, so bump the file to
`chat_questions_v2.jsonl` rather than editing v1 in place. Otherwise results
stored under v1 stop being comparable.
