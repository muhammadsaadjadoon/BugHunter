# Error analysis and debugging of a model

Lab problem 19: the performance of a model has reached a plateau. Analyse the errors systematically, identify the failure modes, propose fixes for the data or the model, and validate them.

| Task | Where |
|---|---|
| The plateau | Section 3 |
| Systematic error analysis | Section 4 |
| Failure modes | Section 5 |
| Fixes for data and model | Section 6 |
| Validation | Sections 2, 7 and 8 |

## 1. Data

| Data | Rows | For the hunt | Sealed | Columns | Outcomes |
|---|---:|---:|---:|---:|---|
| Computer jobs | 4,331 | 3,031 | 1,300 | 7 | fast, long, medium, very fast |
| Parcels | 7,000 | 4,900 | 2,100 | 8 | customs, late, on time |
| Credit | 4,454 | 3,117 | 1,337 | 13 | bad, good |
| Telecom | 7,043 | 4,930 | 2,113 | 19 | No, Yes |

- **Computer jobs:** how long does a job run on a shared high-performance computer?
- **Credit:** is a customer of a shop good or bad? Some incomes are missing.
- **Telecom:** does a customer of a phone company leave?
- **Parcels:** invented, with four hidden bugs:
  - in the depot Karachi, one in four answers was noted the wrong way round (5.0% of all rows),
  - the carrier Swift sends the weight 999 when its scale is broken (12.4%),
  - express parcels to islands are late for reasons that no column shows (5.1%),
  - “customs” is a rare outcome (2.4%).

Sources are in [data/README.md](../data/README.md).

## 2. How mistakes in the analysis itself are avoided

Whoever studies mistakes, repairs the model and tests it on the same rows gets a result that is too good. So:

- **30% of the rows are sealed first.** They are opened once, at the end, for the old and the repaired model.
- **All mistakes come from unseen rows.** The other 70% are divided into five parts. Each part is predicted by a model that learned from the other four. This is done twice with different parts.
- **Fixes are compared on the same rows.** The gain is measured row by row, with a 95% range from redrawn rows.
- **Weak spots must be very clear.** Hundreds of rules are tried. So the limit for chance is divided by their number (Bonferroni).

A test in the project uses answers that are pure chance. The app then finds no weak spot, and the repaired model stays at 50%.

## 3. Why is the model stuck?

The first model is a logistic regression with normal settings. Right answers on unseen rows of the hunt:

| Data | Logistic regression | Random forest | Boosted trees | Last doubling of rows | Mistakes shared by all three | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Computer jobs | 71.4% | 79.7% | 82.1% | +0.5 (−0.2 to +1.2) | 43% | The kind of model |
| Parcels | 71.9% | 79.5% | 79.4% | +0.2 (−0.2 to +0.7) | 45% | A hidden code |
| Credit | 79.3% | 78.7% | 79.3% | +0.9 (+0.2 to +1.6) | 68% | Too few rows |
| Telecom | 79.8% | 79.5% | 79.3% | 0.0 (−0.4 to +0.4) | 78% | Missing information |

- **More rows** would hardly help on three tables. On the credit table, the last doubling still brought a little.
- **Another model** helps clearly with the jobs, because the rules there are bent and combined.
- **On the parcels**, the trees look better too. But the reason is the code 999: trees can cut it off, a straight line cannot. Without the code, the logistic regression is as good as the trees (section 6).
- **On the telecom table**, all three models end at the same place and fail on the same rows. The information is missing in the columns.

## 4. Where do the mistakes come from?

Each mistake gets the first cause that fits, in this order:

| Cause | Computer jobs | Parcels | Credit | Telecom |
|---|---:|---:|---:|---:|
| Suspicious answer | 5% | 9% | 20% | 19% |
| Same inputs, other answer | 0% | 0% | 0% | 1% |
| Hidden or missing value | 0% | 0% | 13% | 0% |
| Rare outcome missed | 41% | 9% | 0% | 0% |
| Unusual row | 2% | 4% | 0% | 0% |
| Weak spot | 21% | 43% | 38% | 44% |
| Close call | 18% | 31% | 26% | 35% |
| Sure and wrong | 13% | 4% | 4% | 0% |
| **Mistakes** | 866 of 3,031 | 1,374 of 4,900 | 648 of 3,117 | 995 of 4,930 |

- **Suspicious answer:** two strong models that had not seen the row are sure of another answer. Rare outcomes are left out, because they always look unlikely.
- **Close call:** the two best answers are less than 20 points apart.
- **Weak spot:** the row belongs to a group with clearly more mistakes than the rest.

## 5. Failure modes

For each weak spot, the real error is compared with the error that the model expects from its own chances. If the real one is much higher, the model does not know that it is weak there. That points to a problem in the data.

**Parcels**

| Bug | Rows | Wrong | Others | On sealed rows before | After the fixes |
|---|---:|---:|---:|---:|---:|
| A code is read as a number | 609 | 27% | 28% | 28% | 28% |
| Close calls | 1,064 | 45% | 23% |  |  |
| Distance km from 456 and stops below 5 | 1,592 | 37% | 24% | 38% | 27% |
| Weight kg from 8.4 and distance km below 681.2 | 1,280 | 38% | 24% | 40% | 21% |
| Depot is Karachi | 987 | 40% | 25% | 37% | 33% |
| Answers that may be wrong | 130 |  |  |  |  |
| “customs” is often missed | 120 | 100% | 26% | 100% | 100% |
| Weight kg from 5.8 and stops below 4 | 1,220 | 33% | 26% | 33% | 23% |
| Service is express and region is island | 246 | 54% | 27% | 43% | 39% |
| Distance km 233 to 456 and stops from 4 | 702 | 36% | 27% | 31% | 18% |
| Unusual rows | 147 | 45% | 28% |  |  |

The code comes first because of what it costs, not because of its rows: these rows are not worse than others. It spoils the whole model.

**Computer jobs**

| Bug | Rows | Wrong | Others | On sealed rows before | After the fixes |
|---|---:|---:|---:|---:|---:|
| This kind of model is too weak | 3,031 |  |  |  |  |
| “medium” is often missed | 360 | 80% | 22% | 81% | 34% |
| Close calls | 532 | 55% | 23% |  |  |
| Compounds from 452 and input fields below 1,018 | 529 | 49% | 24% | 46% | 20% |
| Num pending from 33 | 308 | 47% | 26% | 42% | 26% |
| Input fields 132 to 430 and hour below 16.6 | 577 | 37% | 27% | 34% | 22% |

**Credit**

| Bug | Rows | Wrong | Others | On sealed rows before | After the fixes |
|---|---:|---:|---:|---:|---:|
| “bad” is often missed | 878 | 52% | 8% | 52% | 50% |
| Seniority below 12 and time from 36 | 1,939 | 26% | 12% | 25% | 23% |
| Answers that may be wrong | 129 |  |  |  |  |
| Close calls | 414 | 45% | 17% |  |  |
| Seniority from 2 and records is yes | 421 | 30% | 19% | 31% | 27% |
| Empty cells | 290 | 31% | 20% | 29% | 23% |

**Telecom**

| Bug | Rows | Wrong | Others | On sealed rows before | After the fixes |
|---|---:|---:|---:|---:|---:|
| Contract is Month-to-month | 2,715 | 31% | 7% | 29% | 29% |
| “Yes” is often missed | 1,308 | 46% | 11% | 44% | 46% |
| Monthly charges from 70.55 | 2,467 | 25% | 15% | 21% | 22% |
| Close calls | 773 | 46% | 15% |  |  |

## 6. Fixes, each tried alone

Gain in points on unseen rows of the hunt. Bold: clearly better. ✗: clearly worse. Empty: does not apply.

| Fix, tried alone | Computer jobs | Parcels | Credit | Telecom |
|---|---:|---:|---:|---:|
| Random forest | **+8.3** | **+7.6** | −0.7 | −0.3 |
| Boosted trees | **+10.7** | **+7.5** | −0.1 | −0.6 |
| All three together | **+9.1** | **+7.5** | +0.4 | 0.0 |
| Simpler model | −2.9 ✗ | 0.0 | −0.4 | +0.1 |
| Larger model | **+1.0** | 0.0 | 0.0 | 0.0 |
| Read codes as missing |  | **+8.4** |  |  |
| Mark missing values |  | **+8.6** | **+0.7** |  |
| Leave out suspicious answers | +0.3 | +0.2 | +0.3 | 0.0 |
| Rare outcomes count more | **+1.1** | −0.3 | −1.3 ✗ | −1.6 ✗ |
| Add pairs of columns | **+0.9** | −0.3 | −0.1 | +0.3 |
| Weak spots count more | −0.3 | −3.2 ✗ | −0.4 | 0.0 |
| Move the decision limits | +0.7 | 0.0 | −0.3 | 0.0 |

- **No fix is good everywhere.** More weight for rare outcomes helps with the jobs, and makes three others worse or no better.
- **More weight for weak spots never helps clearly.** A weak spot usually has a reason that weights cannot remove.
- **A large model** helps only where the rules are complicated.

Then the best fix was taken, and others were added only if they helped on top of it.

## 7. Validation on sealed rows

| Data | Before | After | Gain, 95% range | Guessing | Repaired model |
|---|---:|---:|---:|---:|---|
| Computer jobs | 72.9% | 84.8% | +11.9 (+9.5 to +14.5) | 51.0% | Boosted trees, large size |
| Parcels | 71.4% | 80.6% | +9.2 (+7.2 to +10.9) | 54.1% | Logistic regression, codes read as missing, missing values marked |
| Credit | 79.6% | 80.9% | +1.3 (+0.1 to +2.5) | 71.8% | Logistic regression, missing values marked |
| Telecom | 81.0% | 80.8% | −0.1 (−0.7 to +0.5) | 73.5% | Logistic regression, pairs of columns added |

| Data | Mistakes repaired | New mistakes |
|---|---:|---:|
| Computer jobs | 228 | 73 |
| Parcels | 302 | 109 |
| Credit | 38 | 21 |
| Telecom | 17 | 20 |

- Jobs and parcels are much better, and the gain is far beyond luck.
- On the credit table, the gain is small, and its range only just excludes 0.
- On the telecom table, pairs of columns looked a little better during the hunt (+0.3 points). On the sealed rows, nothing is left of it. Without the seal, this would have been reported as progress.

**Starting with a strong model.** The same hunt with boosted trees as the first model:

| Data | Before | After | Gain, 95% range | Guessing | Repaired model |
|---|---:|---:|---:|---:|---|
| Computer jobs | 85.1% | 84.8% | −0.2 (−1.8 to +1.1) | 51.0% | Boosted trees, large size |
| Parcels | 80.0% | 79.8% | −0.2 (−1.2 to +0.7) | 54.1% | Boosted trees, simple size |
| Credit | 80.7% | 80.7% | 0.0 (0.0 to 0.0) | 71.8% | Boosted trees |
| Telecom | 80.4% | 81.2% | +0.9 (−0.2 to +1.8) | 73.5% | Boosted trees, simple size, pairs of columns added |

No gain is proven here. A hunt is most useful when the first model is simple or the data has real defects. A strong model already avoids some bugs, such as codes, but it does not tell you about them.

## 8. What is left?

The search for weak spots was repeated with the repaired model:

| Data | Weak spot that remains | Wrong | The model expects | The model knows it |
|---|---|---:|---:|---|
| Computer jobs | protocol is M | 29% | 9% | no |
| Computer jobs | num pending from 33 and hour below 14.02 | 34% | 10% | no |
| Computer jobs | compounds from 997 and day is Wed | 35% | 12% | no |
| Computer jobs | compounds from 452 and hour 16.6 to 18.2 | 33% | 12% | no |
| Parcels | service is express and region is island | 53% | 23% | no |
| Parcels | depot is Karachi | 34% | 23% | no |
| Parcels | distance km from 456 and stops below 5 | 24% | 29% | yes |
| Parcels | weight kg is 999 and distance km from 98 | 28% | 28% | yes |
| Credit | seniority below 12 and time from 36 | 25% | 24% | yes |
| Credit | seniority from 2 and income is empty | 37% | 27% | no |
| Credit | seniority from 2 and records is yes | 30% | 27% | yes |
| Telecom | contract is Month-to-month | 31% | 30% | yes |
| Telecom | monthly charges from 70.55 | 24% | 24% | yes |

This is the best proof that the method works. In the parcels, the first two weak spots that the repaired model does not know about are exactly two of the hidden bugs: express to islands (53% wrong) and the depot Karachi (34% wrong). In the first search they were in the list too, but further down, between weak spots that came only from the code 999. So a hunt should be repeated after each repair.

**Suspicious answers.** In the parcels it is known which answers are wrong. 130 were suspicious, and 49 of them were really wrong (38%, against 5% of all rows). 197 of 246 wrong answers were not noticed. So a person has to check them, and the list is not complete.

**Wrong answers also spoil the test.** The repaired model is right in 80.6% compared with the table, and in 84.0% compared with the true answers.

## 9. When no fix is left: let the model hand over

Right answers if the model decides only the cases in which it is most sure:

| Data | All cases | 90% | 80% | 70% | 50% |
|---|---:|---:|---:|---:|---:|
| Computer jobs | 84.8% | 88.9% | 91.2% | 93.4% | 96.8% |
| Parcels | 80.6% | 83.3% | 85.6% | 87.1% | 88.9% |
| Credit | 80.9% | 83.7% | 86.5% | 88.7% | 93.0% |
| Telecom | 80.8% | 84.1% | 86.2% | 88.8% | 92.9% |

## 10. Conclusion

1. First find out why the model is stuck. A new model helps only if the kind of model is the limit.
2. Look at the data before the model. One code such as 999 cost more than any other bug in the parcels.
3. Compare the real error of a group with the error that the model expects. The difference shows where something is wrong.
4. Repair, then search again. The list gets shorter and clearer.
5. Prove the result on rows that nobody has looked at. “No fix helps” is a result too.

## 11. Limits

- One division into hunt and sealed rows. The ranges cover the luck of the rows, not of the division.
- A mistake can have several causes, but is counted only once. Another order gives other shares.
- The best fixes were chosen from about a dozen. Their gains in section 6 are therefore a little too high. The sealed rows do not have this problem.

## 12. Repeat it

```bash
cd backend
python ../scripts/make_results.py
```

This takes about 12 minutes on two cores.

## Sources

- C. Northcutt, L. Jiang, I. Chuang (2021). Confident Learning: Estimating Uncertainty in Dataset Labels. Journal of Artificial Intelligence Research 70.
- Y. Chung, T. Kraska, N. Polyzotis, K. H. Tae, S. E. Whang (2019). Slice Finder: Automated Data Slicing for Model Validation. IEEE ICDE.
- C. Dwork, V. Feldman, M. Hardt, T. Pitassi, O. Reingold, A. Roth (2015). The Reusable Holdout: Preserving Validity in Adaptive Data Analysis. Science 349.
- C. K. Chow (1970). On Optimum Recognition Error and Reject Tradeoff. IEEE Transactions on Information Theory 16.
- M. Kuhn, K. Johnson (2013). Applied Predictive Modeling. Springer. (Source of the computer jobs.)

© 2027 Muhammad Saad Jadoon. All rights reserved.
