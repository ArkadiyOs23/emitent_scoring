# Issuer risk scoring

The system estimates how likely a securities issuer is to run up overdue receivables. It collects data on the company from five sources, stores it in PostgreSQL, scores it with a LightGBM model and shows a risk card in Streamlit.

I built it as my graduation project at the Financial University. The company started using it after further work.

Stack: Python, PostgreSQL, LightGBM, scikit-learn, Streamlit.

## Models

The target is `has_bad_debt = 1` when debt older than 90 days is more than 5% of the paid amount. I compared logistic regression, random forest and LightGBM with 5-fold cross-validation.

| Model | Features | ROC-AUC (CV) |
|---|---|---|
| New issuers | 74 external features | 0.8776 |
| Monitoring | 81 features, including payment history | 0.9989 |

The first model is the main result, because a new issuer has no payment history. The monitoring score is so high because that model also sees internal payment data, including a flag for debt older than 90 days, which is close to the target itself.

## Data sources

| Source | Data |
|---|---|
| DaData (company register) | status, legal form, industry code, region, company age, director |
| Fedresurs | bankruptcy, liquidation, active cases |
| Federal Tax Service register | tax registration code, registration date, entity type |
| GIR BO (financial statements) | revenue, profit, assets, ratios |
| Federal Tax Service open data | tax arrears, offenses, headcount, taxes paid |

## How to run

You need PostgreSQL, a DaData token and the internal data on payments, which I can't publish.

```bash
python -m venv venv
venv\Scripts\activate            # Windows
pip install -r requirements.txt

psql -U postgres -c "CREATE DATABASE emitent_scoring;"
psql -U postgres -d emitent_scoring -f db/schema.sql
```

Create `config.py` in the project root. It is not in the repository. It holds tokens, file paths and database settings:

```python
DADATA_TOKEN = "your_token"
DB_HOST      = "localhost"
DB_PORT      = 5432
DB_NAME      = "emitent_scoring"
DB_USER      = "postgres"
DB_PASSWORD  = "your_password"
```

Then:

```bash
python -m etl.pipeline                       # full ETL
python -m etl.pipeline --features            # rebuild the feature table only
python -m model.train                        # train the models
streamlit run app/main.py                    # open the interface
python -m model.predict --inn 7707049388     # score one company
```

## Files

```
app/main.py        Streamlit interface
auth/              login and user management
db/                connection, file loader, SQL schema
etl/               clients for each source and the pipeline
model/train.py     training and model comparison
model/predict.py   scoring for one company
```

The interface and code comments are in Russian.

© 2026 Arkadiy Osipov. All rights reserved.
