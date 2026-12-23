# IT8413 Group Project: Business Location and Licensing (Brief D)

Group G1: Khalifa (Kha73k), Rashed (rashed914), Ahmed (dudeeturtle-crypto)

A web tool for a business support centre in Bahrain. It answers questions about where similar
businesses operate, what each governorate is like, and which registration and licensing rules
apply, from published data and documents only.

## Setup

Built and tested on Python 3.12.

```bash
pip install -r requirements.txt
```

**1. API key.** Create a free key in [Google AI Studio](https://aistudio.google.com/apikey), then put it on
the first line of a file called `api.txt` in this folder, or set the `GEMINI_API_KEY` environment
variable. `api.txt` is ignored by git. Never put a key anywhere else.

**2. Documents.** They are not in this repository because the publishers' terms do not allow republishing without
permission. When the app starts it fetches T1, T5, T6 and T7 from LLOC itself, and keeps each file only if it matches the
copy the evaluation used byte for byte. MOIC's site refuses downloads by programs, so download T2 and T3 by hand from the
pages linked in [`sources/SOURCES.csv`](sources/SOURCES.csv) into the path in their `local_file` column, under
`sources/`. T4 is a web page: print it to PDF from the browser. The app answers from whatever documents it has and names
the missing ones on the Ask tab. The evaluation scripts stop instead if any document is missing.

**3. Prepare the data.** This writes `data/` from the raw files in `sources/data/`. The cleaning decisions
are recorded in [`data/preparation_log.md`](data/preparation_log.md).

```bash
python prepare_data.py
```

## Run

```bash
streamlit run streamlit_app.py
```

Then open http://localhost:8501. On Windows, double-click `start.bat` instead: it installs the requirements, starts the
app and opens the browser.

**Online (Streamlit Community Cloud).** Our copy runs at
https://kha73k-it8413-group-project--streamlit-app-suqdlj.streamlit.app. To make your own: sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub, choose
*Create app*, pick this repository, branch `main`, main file `streamlit_app.py`, Python 3.12. Under *Advanced settings >
Secrets* add one line, `GEMINI_API_KEY = "your key"`. The key stays in Streamlit's settings, never in the repository.
The online copy has T1, T5, T6 and T7 only (see step 2) and keeps its query log only until the app restarts.

- **Dashboard:** filters, summary figures, four charts and a map. Every panel has a table view.
- **Ask:** questions in one session, with citations you can open and the functions that computed each figure.
- **Query log:** every question with its answer, citations, latency and tokens, plus the model and settings.
- **Sources:** publishers, links, retrieval dates, limits of use and the licence statement.
- **Download area profile:** a report for the current filters and the questions asked in the session.

## Evaluate

How every run is done and scored: [`evaluation/EVALUATION_PLAN.md`](evaluation/EVALUATION_PLAN.md). The questions are in
`evaluation/test_set.csv`, split into development and held-out. The test set, all answers and all scores are in
[`evaluation/IT8413_G1_Test_Set_and_Results.xlsx`](evaluation/IT8413_G1_Test_Set_and_Results.xlsx). Six questions were
replaced on 14 December at the tutor's request (plan, section 9).

```bash
python evaluation/run_eval.py --mode v1
```

`--mode` is `control`, `baseline`, `v1`, `v2`, `v3` or `v4`. This runs the development questions only and writes
`evaluation/results/trial/`. A run that stops can be continued with the same command. `--dry-run` shows the plan and
sends nothing. The baseline sends every source in the prompt, so it runs at about one question a minute.

Held-out questions run only in the final evaluation, with `--final --label final`.

| Script | What it does |
|---|---|
| `build_test_set.py` | Computes the ground truth from the raw data and checks every document quote |
| `run_eval.py` | Runs the questions through one version of the tool |
| `fill_template.py` | Puts the questions, answers and scores into the workbook |
| `retrieval_eval.py` | Compares ways to split and rank the documents |
| `repeat_eval.py` | Asks ten development questions three times on v2 and v3, to see how steady they are |
| `refusal_eval.py` | Asks new questions to v3 and v4: does the tool decline although the sources have the answer, or answer although they do not? |
| `self_check_eval.py` | Measures how often the tool's self-check catches an error |
| `replay_calls.py` | Runs every recorded function call again and checks that the submitted code gives the same results |
| `parts_trial.py` | A trial that is not in the tool: searching the parts of long articles |
| `benchmark_pack.py` | Writes the files for the benchmark in Claude Projects |

Results are in `evaluation/results/`: `final/` holds the scored runs and the benchmark with its
screenshots (plus four questions checked in a free account), `second_run/` the same questions asked once more,
`development/` the runs that led to v2, v3 and v4, and `checkpoint/` the control run of week 10.

## How it works

| File | Role |
|---|---|
| `prepare_data.py` | Cleans the datasets into `data/` and adds the area name of each block |
| `analytics.py` | Dashboard figures and the report |
| `retrieval.py` | Splits the documents into passages and ranks them, by shared words (v1, v2) or by meaning (v3, v4) |
| `tools.py` | The functions the model can call. Every data figure comes from here |
| `pipeline.py` | Answers a question in any version, checks the answer, writes the log |
| `llm.py` | Gemini client, paced under the limits, stops when the daily quota is used up |
| `config.json` | Model, limits, prices, and what each version changes |
| `streamlit_app.py`, `design/` | The web application |
| `evaluation/` | Test set, plan, run scripts and results |

The app answers with the latest version (v4). The app and the evaluation call the same `pipeline.answer()`, so results
come from the submitted tool.

`data/passage_vectors.json` holds one vector per document passage, for the search by meaning. If a document changes, make
it again with `python retrieval.py --embed`.

## Sources and licence

Full register with publisher, URL, licence and retrieval date: [`sources/SOURCES.csv`](sources/SOURCES.csv).

Datasets provided by the Information & eGovernment Authority (iGA) and the Urban Planning and Development
Authority (UPDA) via www.data.gov.bh are governed by the Bahrain Open Government Data License available at
www.nea.gov.bh/Documents/OpenDataLicense.pdf. To the fullest extent permitted by law, the government is not
liable for any damage or loss of any kind caused directly or indirectly by the use or availability of the
datasets or any derived analyses or applications.

Area names: `sources/data/block_areas.csv` is our own lookup from block number to area, because the published data names
blocks only. It uses official place names from the iGA open data, the Ministry of Housing, and OpenStreetMap
(© OpenStreetMap contributors, https://www.openstreetmap.org/copyright). The file is available under the
[Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Every row names its evidence, and
`python sources/check_block_areas.py` checks the official place names against the open data portal.

All analysis and transformation of the data in this tool is by IT8413 Group G1 and is not attributed to the
Information and eGovernment Authority or any government entity.

## Use of AI

Built with Claude Code, directed by the group. Claude also drafted the test questions and the list of block areas, ran
the evaluation, and proposed the score of every answer. Members checked these against the sources and the logs: each of us
checked 70 of the 210 scores. This was an absolute headache to do manually, but we did for the sake of this course. Before
submission another AI agent (Claude Fable 5.2) checked the workbook against the result files.

All of us have a paid Claude plan, but every model that answered the test questions is free, as the course requires: Gemini 3.5
Flash-Lite on the free tier of Google AI Studio, and Claude Sonnet 5.5 at medium effort in Claude Projects, which the free plan
offers as well.
