<p align="center"><img src="frontend/public/logo.svg" width="92" alt=""></p>

<h1 align="center">BugHunter</h1>

<p align="center">A web app that finds out where a model is wrong, why, and proves that a fix works.</p>

<p align="center">
<a href="https://github.com/muhammadsaadjadoon/BugHunter/actions/workflows/ci.yml"><img src="https://github.com/muhammadsaadjadoon/BugHunter/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
<img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
<img src="https://img.shields.io/badge/scikit--learn-ML-F7931E?style=flat-square&logo=scikitlearn&logoColor=white" alt="scikit-learn">
<img src="https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=111" alt="React">
<img src="https://img.shields.io/badge/TypeScript-Web%20app-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript">
</p>

![BugHunter: mistakes are not spread evenly, they live somewhere](docs/screenshots/readme-feature.png)

Every model stops getting better at some point. Then people try one model after another and hope. BugHunter works in order:

1. **Find the mistakes** on rows that the model has not seen.
2. **Name their causes:** weak spots, hidden codes, wrong answers in the table, rare outcomes, close calls.
3. **Try the fixes**, each one alone, then together.
4. **Prove the result** on rows that stayed sealed until the end.

## What came out

A logistic regression that is stuck, on four tables. Right answers on sealed rows:

| Data | Before | After | Gain, 95% range | Guessing | Repaired model |
|---|---:|---:|---:|---:|---|
| Computer jobs | 72.9% | 84.8% | +11.9 (+9.5 to +14.5) | 51.0% | Boosted trees, large size |
| Parcels | 71.4% | 80.6% | +9.2 (+7.2 to +10.9) | 54.1% | Logistic regression, codes read as missing, missing values marked |
| Credit | 79.6% | 80.9% | +1.3 (+0.1 to +2.5) | 71.8% | Logistic regression, missing values marked |
| Telecom | 81.0% | 80.8% | -0.1 (-0.7 to +0.5) | 73.5% | Logistic regression, pairs of columns added |

- **Computer jobs:** the kind of model was the limit. “Medium” jobs were found in 19% of the cases, now in 66%.
- **Parcels:** one number was the problem. The value 999 stood for a broken scale, and the model took it for a weight.
- **Credit:** a small gain, because missing incomes say something about the customer.
- **Telecom:** nothing helps. Three kinds of model make 78% of the mistakes together. The app says so, and does not sell luck as progress.

**Does the hunt find real bugs?** The parcels are invented, and four bugs were hidden in them on purpose. The code 999 is found and repaired. After the repair, two more stand at the top of the list by name: depot Karachi, where answers were noted wrong, and express parcels to islands, where no column explains the delay. It also reports that the rare outcome “customs” is always missed, but no fix could repair that.

**With a strong model at the start, the picture changes.** The same hunt with boosted trees gives no proven gain on any of the four tables. All results are in [docs/REPORT.md](docs/REPORT.md).

## Start

You need Python 3.11 or newer. The web part is already built, so Node.js is not needed.

**Windows:** double-click `start_windows.bat`.

**Any system:**

```bash
git clone https://github.com/muhammadsaadjadoon/BugHunter.git
cd BugHunter
python run.py
```

The first start installs the Python packages and takes a few minutes. Then the app opens at http://localhost:8000. You can look around as a guest.

In VS Code, open the folder and press `Ctrl+Shift+B`.

## Tour

### Sign in

![Mistakes are not spread evenly, they live somewhere](docs/screenshots/readme-signin.png)

**Find out where your model is wrong, and why.** Or continue as a guest.

### Home

![Your model stopped getting better, find out why](docs/screenshots/readme-home.png)

**Find the mistakes, name their causes, try the fixes, prove them** on rows that stayed sealed until the end.

### Hunting

![Asking other kinds of model](docs/screenshots/readme-hunting.png)

**You can leave this page.** A message appears when the hunt is over.

### Summary

![No fix helps, the limit is in the data](docs/screenshots/readme-summary.png)

**Proof on sealed rows, before and after.** When nothing helps, the app says so.

### Bugs

![Empty cells, no harm found here](docs/screenshots/readme-bugs.png)

**Worst first.** Each bug says where it lives, what it costs, and whether the sealed rows confirm it.

### Fixes

![No single fix helps clearly](docs/screenshots/readme-fixes.png)

**Every fix, tried alone,** on the same rows and the same five parts as your model.

### Why is it stuck?

![The columns are the limit](docs/screenshots/readme-stuck.png)

**Hidden code, kind of model, too few rows, or missing information.** More rows, other models and larger models all end at about the same place.

## The app

| | |
|---|---|
| ![Why is it stuck](docs/screenshots/02-stuck.png) **Why is it stuck?** Hidden code, kind of model, too few rows, or missing information. | ![Bugs](docs/screenshots/03-bugs.png) **Bugs.** Worst first, with your decision and notes. |
| ![Mistakes](docs/screenshots/04-mistakes.png) **Mistakes.** Every wrong row, what pushed the model, and the most similar rows. | ![Check answers](docs/screenshots/05-answers.png) **Check answers.** Keep or correct suspicious answers, then hunt again. |
| ![Fixes](docs/screenshots/06-fixes.png) **Fixes.** Gain and range of each fix, and how they were joined. | ![Your own fix](docs/screenshots/07-lab.png) **Your own fix.** Build one, compare it, and open the seal if you are sure. |
| ![New rows](docs/screenshots/08-use.png) **New rows.** Predictions with a warning in weak spots. | ![Home](docs/screenshots/09-home.png) **Home.** All projects, before and after. |
| ![Live](docs/screenshots/10-live.png) **Live.** Watch the hunt while it runs. | ![Dark](docs/screenshots/11-dark.png) **Dark colours.** |

Also inside: a [report](docs/screenshots/12-report.png) to print, CSV downloads, an API, search with `Ctrl+K`, notifications, and profiles.

## Use your own data

CSV, Excel or Parquet, up to 100 MB, with at least 300 rows. The column to predict can have up to 12 different values, each at least 20 times. A number becomes “above or below the middle”.

A hunt takes under a minute in the quick setting and one to four minutes in the normal one, on two cores.

## API

Create a key under Account, then:

```python
import requests

r = requests.post(
    "http://localhost:8000/api/v1/projects/PROJECT_ID/predict",
    headers={"Authorization": "Bearer YOUR_KEY"},
    json={"rows": [{"column": "value"}]},
).json()
for row in r["results"]:
    print(row["answer"], row["sure"], row["warning"])
```

## Folders

```text
backend/bughunter/
├── engine/
│   ├── study.py      the whole hunt: mistakes, causes, fixes, sealed proof
│   ├── segments.py   search for weak spots
│   ├── models.py     models, and everything a fix can change
│   └── data.py       reads tables, finds codes such as 999
├── jobs.py           runs hunts and experiments in the background
└── api.py            accounts, projects, corrections, public API
backend/samples/      four tables (see data/README.md)
frontend/src/         React and TypeScript
scripts/              builds the samples and the numbers of the report
```

```bash
cd backend  && pip install -r requirements-dev.txt && python -m pytest   # 32 tests
cd frontend && npm ci && npm test                                        # 10 tests
python run.py --build                                                    # after changes in frontend/src
```

The search for weak spots, the causes, and the choice of fixes are written in this project. The single models come from scikit-learn.

## Limits

- A suspicious answer is a question, not a proof. In the parcels, where the truth is known, 49 of 130 suspicious answers were really wrong.
- The app predicts classes, not amounts.
- Rows are divided at random. If your rows follow each other in time, the result can be too good.
- Weak spots are simple rules with one or two conditions. More complicated ones are not searched.

## Author

**Muhammad Saad Jadoon**, University of Haripur
[Portfolio](https://muhammadsaadjadoon.netlify.app) | [LinkedIn](https://www.linkedin.com/in/muhammad-saad-jadoon) | [GitHub](https://github.com/muhammadsaadjadoon)

© 2027 Muhammad Saad Jadoon. All rights reserved. This project is not open source.
