# Issuer risk scoring

A tool that estimates the risk of overdue debt before a company starts working with a new client. You enter a tax ID, and in 15 to 25 seconds it collects data from five public sources, shows a company card, a risk score and the reasons behind it.

Stack: Python, PostgreSQL, LightGBM, scikit-learn, Streamlit.

<img src="images/scoring.png" width="760" alt="Company card with risk score and risk factors">

*The company on the screenshot is made up. The interface is in Russian because its users are.*

## The problem

A securities registrar keeps shareholder records for issuers and bills them for it. Some issuers pay late, and part of that debt is never collected. Before a contract, analysts checked companies by hand in two or three registries, which took from ten minutes to several hours. The company learned about a bad payer only after the debt had grown.

I built this prototype at work and defended it as my bachelor's thesis in 2026. The company tested it on real issuers and recommended it for use.

## Results

The model for new issuers uses only public data and reaches ROC-AUC 0.88.

<img src="images/models.png" width="640" alt="ROC-AUC of three algorithms">

What matters most in this model:

- age of the company and tenure of its director
- change in assets, equity and revenue from year to year, more than their size
- taxes paid and income reported to the tax service
- industry and region

There is a second model for current clients. It also gets their payment history and scores 0.999. I don't treat this as a forecast: one of its features is a flag for debt over 90 days, and the target is built from the same debt. The model describes the current state of a client.

## How it works

```mermaid
flowchart LR
    A["DaData<br>company registry"] --> E[ETL]
    B["Fedresurs<br>bankruptcy"] --> E
    C["Tax service<br>registry EGRUL"] --> E
    D["GIR BO<br>financial statements"] --> E
    F["Tax service<br>open data"] --> E
    I["Internal data<br>turnover and debt"] --> E
    E --> P[("PostgreSQL<br>feature store")]
    P --> M["LightGBM<br>two models"]
    M --> U["Streamlit app"]
    P --> U
```

1. Each source has its own client in `etl/`. If one service does not answer, the score uses the rest.
2. The tax service publishes open data as thousands of XML files. The parser loads all 2.5 million companies in about 15 minutes, so the tool also works for companies it has never seen.
3. The pipeline joins the sources by tax ID and adds ratios, changes from year to year and comparison with the industry median. The result is 74 features from public data and 7 from internal data.
4. The target is 1 if debt older than 90 days is more than 5% of paid invoices.
5. The app turns the probability into four levels: low (under 35%), medium, elevated and high (over 70%). It saves each check with the date and the analyst's name.

<img src="images/history.png" width="760" alt="Log of checks">

The app has three roles (analyst, manager, administrator), and passwords are stored as bcrypt hashes.

## Limitations

- The data has several years for each company, and cross-validation splits rows at random. Rows of one company can land in both train and test, so 0.88 may be optimistic. A split by company is the next check I would run.
- Public data is a snapshot at the time of collection, while debt covers 2022 to 2025. For past years the model sees newer company data than it would have had then.
- Logistic regression got features without scaling, so it is a weak baseline.
- Financial statements are available for about 70% of issuers.
- The pipeline starts by hand. A schedule would be the next step.

## Try the demo

The real data and trained models belong to the company and are not in this repository. The demo creates 600 made-up companies, sends them through the same pipeline and trains the models on them. The scores in the demo only show how the tool works.

You need Python 3.11 or newer and PostgreSQL.

```bash
git clone https://github.com/ArkadiyOs23/emitent_scoring.git
cd emitent_scoring
pip install -r requirements.txt

createdb -U postgres emitent_demo
python -m demo.prepare
streamlit run demo/app.py
```

The demo connects as `postgres` with the password `postgres`. For other settings, set `DEMO_DB_URL`, for example `postgresql+psycopg2://user:password@localhost:5432/emitent_demo`.

Log in as `demo` with the password `demo123` and try the tax IDs `0000000001`, `0000000002` and `0000000003`.

## Run on your own data

```bash
cp config.example.py config.py      # then add the DaData token, database and file paths
createdb -U postgres emitent_scoring
python -m db.connection             # create tables
python -m etl.pipeline              # collect data and build features
python -m db.loader --all           # load everything to PostgreSQL
python -m model.train               # compare algorithms and train both models
streamlit run app/main.py
```

Create the first administrator from Python:

```python
from auth.auth import create_user
create_user("admin", "your-password", "Your Name", "admin")
```

## Files

```
app/main.py         Streamlit interface
auth/               login, roles, registration requests
db/                 connection, schema and loader
etl/                clients for five sources and the pipeline
model/              training and prediction
demo/               made-up data and the demo app
config.example.py   settings template
```

Comments in the code are in Russian.

© 2026 Arkadiy Osipov. All rights reserved.
