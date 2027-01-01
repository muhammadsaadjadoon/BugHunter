# Data

The four tables are in `backend/samples`. `scripts/prepare_data.py` builds them.

| File | Rows | Predicts | Source |
|---|---:|---|---|
| `jobs.parquet` | 4,331 | `run_time`, four classes | `hpc_data` from the R package [modeldata](https://github.com/tidymodels/modeldata). Jobs in a high-performance computing environment, from the book *Applied Predictive Modeling*. |
| `credit.parquet` | 4,454 | `status`, good or bad | `credit_data` from modeldata, originally from the course of L. A. Belanche Muñoz. |
| `telecom.parquet` | 7,043 | `churn`, yes or no | `wa_churn` from modeldata, originally an example data set of IBM Watson Analytics. |
| `parcels.parquet` | 7,000 | `result`, three outcomes | Invented by `scripts/prepare_data.py`, with four hidden bugs. |

The package modeldata has the MIT licence. Only names and the writing of values were changed: column names in lower case, 0 and 1 as No and Yes, and clear names for the classes of `jobs`.

**Telecom** is an example that IBM made for teaching. It is not known to describe real customers.
