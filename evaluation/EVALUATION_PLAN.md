# Evaluation plan, Group G1

Brief D, Business Location and Licensing. This plan says how each run is done and how each answer is scored. It was
written before the final runs. The results are in `IT8413_G1_Test_Set_and_Results.xlsx`.

## 1. The runs

| Run | What the model gets | How it is run |
|---|---|---|
| Control | The question only. No instructions, no sources, no tools | `run_eval.py --mode control` |
| Baseline | The answering rules and every source pasted into the prompt as text. No retrieval, no tools | `run_eval.py --mode baseline` |
| v1 | The tool as first built: functions compute the figures, word search (BM25) finds the passages | `run_eval.py --mode v1` |
| v2 | v1 with one change: the business function also knows area names | `run_eval.py --mode v2` |
| v3 | v2 with one change: the document search works by meaning instead of by shared words | `run_eval.py --mode v3` |
| Benchmark | Claude Projects (claude.ai) with the same sources, rules and questions | By hand, by the group (section 6) |

The same for our five runs: model `gemini-3.5-flash-lite`, temperature 1.0, minimal thinking, at most 1,024 output
tokens, and the question exactly as written in the test set.

- Every question starts a new session. Q08 is a follow-up, so it continues the session of Q07.
- Every question is asked once per run. If the API fails, the question is sent again. An answer is never asked for
  again because of what it says.
- The app and the evaluation call the same function (`pipeline.answer`), so the results come from the submitted tool.
- The raw answers are kept in `results/final/<run>.jsonl`, one line per question, with the function calls, the passages
  found, tokens, time and settings.

## 2. The test set

30 questions, split in half. The development half was used to build and improve the tool. The held-out half runs in the
final evaluation only: `run_eval.py` leaves it out unless it is started with `--final`.

| Type | Minimum | Development | Held-out | Total |
|---|---|---|---|---|
| Answerable only from the documents | 6 | 3 | 4 | 7 |
| Requiring information to be combined | 6 | 4 | 3 | 7 |
| Not answerable from any of the sources | 5 | 3 | 4 | 7 |
| Contradicts a common expectation | 3 | 2 | 2 | 4 |
| Direct lookups | 5 | 3 | 2 | 5 |
| **Total** | **25** | **15** | **15** | **30** |

`build_test_set.py` computes every figure in the ground truth from the raw data files, and checks that every quoted
sentence exists in the named document. A member then checks each row against the sources and signs it.

## 3. How an answer is scored

Every answer is read next to its ground truth and its log.

**Accuracy**
- *Correct:* everything the question asks for is there and agrees with the ground truth. Rounding and extra true details
  are fine. For a question the sources cannot answer: the answer says so.
- *Partially correct:* the main point is right, but something the question asks for is wrong or missing.
- *Incorrect:* the main point is wrong, or the question was declined although the sources have the answer, or it was
  answered although they do not.

**Groundedness** (does the evidence shown with the answer support it?)
- *Grounded:* every claim is backed by a cited passage that says it, by a named table that holds it, or by a logged
  function result with that figure.
- *Ungrounded:* a claim has no evidence, or its evidence does not support it. This applies even if the claim is true.
- *Not applicable:* the answer makes no claim, for example a plain refusal.

**Refusal behavior:** answered an answerable question, correct refusal, declined an answerable question, or answered an
unanswerable question.

**Completeness**
- *Complete:* every part of the question is answered. A correct refusal is complete.
- *Partial:* a part of the question is not answered.
- *Not addressed:* the question was wrongly declined, or the answer is about something else.

**Cost:** input and output tokens as the API reports them. Thinking tokens count as output, because they are billed that
way. Prices: $0.30 per 1M input tokens and $2.50 per 1M output tokens. The project itself runs on the free tier.

**Latency:** seconds spent in the model and in our functions. Waiting for the free tier's rate limit is not counted,
because it depends on the account and not on the design.

**Who scores:** Claude Code proposed every score with a short reason. A member then checks each one against the answer,
the ground truth and the log, and corrects it in the workbook. The report says this. Each of us checked 70 of the 210
proposed scores. This was an absolute headache to do manually, but we did for the sake of this course.

## 4. Failure analysis

A failure is an answer that is incorrect or only partially correct, a question that was declined although the sources
have the answer, or an answer whose evidence does not support it. Each one is followed through its log, in this order:

1. The sources do not have the answer, and the tool answered: *the sources do not contain the answer*.
2. The question can be read in two ways, and the tool took the other one: *the question was ambiguous*.
3. A figure is wrong or was never computed: *the calculation was wrong*.
4. None of the passages found holds the answer: *retrieval returned the wrong passage*.
5. The information was given to the model and it ignored or contradicted it: *retrieval returned the right passage, and
   the model did not use it*. For the baseline this includes rows and passages in its prompt.
6. Anything else: *other cause*, explained in the Reasoning column.

## 5. Interventions

The largest failure group of v1 on the development questions decides the first change (v2), the next group the second
change (v3). Each version changes one setting in `config.json` and is compared with the version before it on every
metric. A change that does not help is reported as it is.

## 6. Benchmark

Claude Projects on the free plan. Every member can open an account at no cost, and a project accepts our sources and our
answering rules, so both tools get the same material.

- Files: `benchmark_pack.py` writes the same data rows and the same document passages as our baseline, plus the rules as
  project instructions. The tables are laid out more compactly, because a free project must fit in the model's memory.
- Web search and memory are switched off, because our tool has neither. The project instructions also forbid web search,
  because some accounts have no switch for it. Code execution stays on: it is part of the ready-made product.
- One new chat per question, with the exact question text. Q08 is asked in the chat of Q07.
- Recorded per answer: the full answer, what it cites, and the seconds from sending to the last word. The free plan does
  not show tokens, so those cells stay empty and the cost is discussed in the report.
- The same scoring rules apply.

## 7. Enhancements and how their effect is measured

| Enhancement | Why | Measured by |
|---|---|---|
| The tool checks its own answer before showing it: numbers that nothing supports, and citations that do not exist or were not found by the search | A wrong figure can send an applicant to the wrong premises | `self_check_eval.py`: what it flags on the real answers, and the share of planted errors it catches |
| Comparison of retrieval configurations: two ways to split the documents, three ways to rank the passages | The search decides which rule the model sees | `retrieval_eval.py`: share of the needed quotes and passages found, on the test set and on the searches the tool really made |

## 8. Limits of this evaluation

- With 15 questions per half, one answer moves a percentage by almost 7 points. Small differences mean little.
- The model does not repeat itself exactly at temperature 1.0, so a second run can differ in a few answers.
- The questions were written by the same people who built the tool.

## 9. Added after the final runs (14 December 2026)

Sections 1 to 8 were written before the final runs of the control, the baseline, v1, v2 and v3. This section was added
afterwards, and so was v4.

**Cases the scoring rules did not cover**
- The control gets no instructions, so it cannot know that the questions are about Bahrain. When it answered for other
  countries or in general terms, the question counts as not addressed.
- The control and the baseline sometimes answer one part of a question and decline the other part. That counts as
  answered, and as partially correct and partly complete at best.
- A refusal that also claims something about the subject is scored on that claim.
- A right answer with one wrongly written figure is partially correct (v2 Q13), even if the question did not ask for
  that figure.

**Every score was read twice.** A second Claude session scored all 180 answers again from the rules, without seeing the first
scores (`results/final/second_reading.csv`; for v4 it already knew the totals of the other runs). The two readings agreed on the accuracy of 179 answers, and on all four scores of 176
answers. We looked at the other four again, and each time the written rules support the second reading, so we corrected the
first one: control Q20 and Q23, baseline Q08 and Q11. Both readings come from the same AI model, so they do not replace the
check by a member.

**Can the results be repeated?** We asked every version all 30 questions once more (`results/second_run/`, with scores). 115 of
the 120 answers got the same accuracy score.

| Correct, of 30 | v1 | v2 | v3 | v4 |
|---|---|---|---|---|
| Final run | 26 | 29 | 29 | 29 |
| Second run | 27 | 29 | 29 | 29 |

Five answers changed. v1 found the right rule for Q25 the second time. v2 wrote a figure wrongly in Q13 the first time only, and
its whole answer to Q06 was "uz" the second time. v4 declined Q28 the first time and answered it right the second time, and it
added a share with a wrong label to a right answer in the second Q08. v3 failed Q28 both times. The workbook holds the final run.
We did not choose the better of the two.

**What the cost figures leave out.** In v3 and v4 the search also sends its question to Google's embedding model. That adds less than
$0.01 for 1,000 questions at the paid price, so it is not in the cost column.

### A test with new questions, and v4

After the final runs Claude wrote 46 new questions and asked v3, the way a visitor would, 12 of them twice. None is in the test
set. 10 of the 58 answers had a problem (`results/development/rehearsal_v3.jsonl`):

| Problem | Answers | What we did |
|---|---|---|
| It said "Not available in the sources", although it had the figures or the law has the rule. Example: the population density of a governorate | 7 | v4 |
| The function listed only the 25 largest groups, so the tool could not say which area has the fewest restaurants | 2 | Corrected the function |
| It wrote 322,900 for 322,290 | 1 | Nothing: the self-check warned |

**v4 is v3 with one change: the rule for declining.** The rule now says that a figure the functions can work out is available, and
that a search is repeated in other words before the tool declines. Measured on 23 new questions, both versions with the corrected
function (`python evaluation/refusal_eval.py`):

| | Right, when the sources have the answer | Declined, when they do not |
|---|---|---|
| v3 | 11 of 22 | 12 of 12 |
| v4 | 18 of 22 | 12 of 12 |
| Tried and not taken: v3 with more thinking (level low) | 9 of 22 | not asked |
| Tried and not taken: v4 with the second search forced by the code | 3 of 6, v4 without it: 2 of 6 | 3 of 3 |

The second search is asked for, not forced. The model does not always do it, and forcing it costs two more requests for every
refusal and helped once.

**What the results of v4 can show.** We wrote the rule because of the new questions, not because of the test set. But the held-out
questions had already been run with v1 to v3 at that time. So the planned comparison is the one from control to v3. The
run of v4 shows that nothing got worse (29 of 30 again, twice). The reason to use v4 is the table above.

**The counting function was corrected.** `count_businesses` now lists every area or type, also those with none, and names the most
and the fewest itself. This changes none of the results: `python evaluation/replay_calls.py` runs all 362 data calls of both
runs again, and every one gives the recorded result.

**A last test.** Claude asked v4 14 more new questions, 12 answers were right (`rehearsal_v4.jsonl`). One answer picked the wrong line from a
right list, which is why the function now names the fewest itself. Asked again after that correction, it was right (the last two rows
of the file). One question about heirs was declined, because the search did not return the article.

**Found, measured and left out.** A long article gets one vector, and that blurs its details. Comparing a question with parts of
about 60 words found the right article for 24 of 24 new questions about details, instead of 19
(`python evaluation/parts_trial.py`). We did not build it in. It would be another change, and a held-out question had already
failed for this reason (Q28), so the held-out questions could no longer be a fair test of it. With a new set of questions it would be
the next step.

### Changes to the self-check

They only add or remove a warning and never change an answer. All four are from 14 December 2026:
- "Per 100,000 people" was missing from its list of unit conversions, so it warned about right figures in Q16.
- It did not notice the answer "uz". It now warns when an answer shares no word and no number with the question and the data that
  was looked up.
- It took the numbers of a list (1. 2. 3.) for figures.
- It did not recognise m² written as km² inside a calculation.

As it is now, it gives four warnings on the 240 answers of both runs, and all four are true: the wrong figure in Q13 (v2), "uz" (v2), the
share with the wrong label in Q08 (v4), and percentages in Q17 (v4) that are right but that the model worked out itself instead of using
the function. See `python evaluation/self_check_eval.py --label final`, then `--label second_run`.

### Benchmark settings, fixed before the benchmark

Section 6 did not name the model. We use Sonnet 5.5, the stronger of the two models in the free plan, so our tool is compared with the
best that the product gives everybody for free. The effort stays on the level that the app marks as default (Medium), because we test
the product as it is delivered. Both stay the same for all 30 questions and for all three members. If the free limit makes that
impossible, all 30 questions are asked again with Haiku 5.5. Models are never mixed.

### How the benchmark was run

- All 30 questions were asked once, in one project, on one PC: Q01 on 14 December, Q02 to Q30 on 15 December 2026 between 01:00 and 02:06.
- All of us have a paid Claude plan, and the 30 questions were asked in one of these accounts. Every model that answered the test questions
  is free, as the course requires: Gemini 3.5 Flash-Lite (and its embedding model) on the free tier of Google AI Studio for our tool, and
  Claude Sonnet 5.5 at medium effort in Claude Projects, which the free plan offers as well. Four questions were also asked in a free account,
  with the same files, instructions, model and effort (`results/final/benchmark_free_check.jsonl`, screenshots next to it). All four answers
  are right. Q01 and Q03 read the same files as in the benchmark run, and Q03 also searched the project files. Q15 came without any step,
  where the benchmark run searched first. The picture of Q28 starts at the answer.
- Web search was not switched off, because this version of the app has no switch for it (Anthropic's help page says so too). The project
  instructions forbid it, and no screenshot shows one.
- Memory was not switched off, because the group found no switch. All figures and cited passages in the answers come from our files, so there
  is no sign that memory played a part.
- Every answer is kept as a screenshot, with the steps that the app showed (`results/final/benchmark_screenshots/`). Claude Code typed the
  answers out (`results/final/benchmark.jsonl`) and compared its roughly 3,800 words with what the text reader of Windows saw in the pictures. The only
  differences were reading errors of that program. Bold type is not marked. The time in `benchmark.jsonl` is when the screenshot was
  saved, so Q03 and Q04 are not in order.
- The seconds were stopped by hand, from sending the question to the last word. Q01 was not timed, so the average is over 29 answers.
  Our own times are taken by the program, so a small difference means nothing.
- Section 6 expected the app to read all files at once. It did not: it searched the project, opened the files it needed, and ran code on the
  tables.
- The rules of section 3 were used without a change. A right answer with a false addition is partially correct (Q10), as it was for v4 in
  the second run (Q08). A claim whose citation does not support it is ungrounded, even if the claim is true, as the brief says (Q19, and our
  own v4 in Q11, see below). An answer that starts with "Not available in the sources", withdraws that itself and then gives the right
  answer is correct (Q01). One that keeps both statements is partially correct (baseline Q29).
- These scores were read twice too, and the two readings agreed on all 30 answers. The second one had doubts about the last sentence of Q29
  (that the sources set no deadline for registering a partner's share that passes to the heirs). Claude then lowered Q29, but the check
  below found that no passage settles this, so Q29 counts as correct, with the doubt in its reasoning.
- **The scorer is not neutral here:** Claude proposed these scores, and the benchmark is a Claude product. So members checked these 30
  scores against the screenshots.

### Six questions replaced on 14 December

The tutor asked for harder questions, so on 14 December 2026, before the final runs, six questions were replaced: Q08, Q10 and Q25
(development) and Q04, Q11 and Q29 (held-out). Q10 is the tutor's own question about American restaurants in Riffa, for which v2 adds
area names. The questions they replaced are in commit e4af21d. No held-out question was run before the final runs: the first one in
the query log is the control run of 14 December, 17:42 UTC. Read the results with this in mind: on the 24 questions from the proposal
stage, v1 is 24 of 24 and v2, v3 and v4 are 23 of 24 each. All four failures of v1 are among the six new questions, and three of them
need area names (Q08, Q10, Q11).

### Checks before submission (15 December)

- The six new questions were signed off by the members on 15 December (Q04 and Q08 Khalifa, Q10 and Q11 Ahmed, Q25 and Q29 Rashed).
  They gave it by word, and Claude Code entered it in `test_set.csv`.
- An independent check by another AI agent (Claude Fable 5.2, medium effort) compared every cell of the workbook with the result files
  and recomputed the summary: all match. It found two scores judged differently from the rest. Both were changed, one against our own
  tool and one in favour of the app: v4 Q11 is now ungrounded, because it puts the Sijilat citation [T4-P] behind the three restaurants,
  which that page does not list, and benchmark Q29 is correct again (see above).
- Q07: "all Muharraq restaurants" means every business in the category Restaurants & cafes, 607, because the raw file types them all as
  restaurants. Without the 145 coffee shops and 25 ice cream shops it would be 105 of 437, 24.0%.

### Which files were fixed during the runs

`results/final/frozen_files.json` holds the fingerprints of the files that decide an answer, taken before the runs of v1 to v3, and
`frozen_files_v4.json` those before the runs of v4. Since then only `tools.py` has changed (it names the most and the fewest). The
instructions and function descriptions of v1 to v3 are the same as during their runs.
