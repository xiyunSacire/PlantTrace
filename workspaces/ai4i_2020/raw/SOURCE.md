# AI4I 2020 source provenance

- Dataset: AI4I 2020 Predictive Maintenance Dataset (UCI Machine Learning Repository, dataset 601)
- Author/owner: Stephan Matzka; UCI Machine Learning Repository
- Citation: AI4I 2020 Predictive Maintenance Dataset [Dataset]. (2020). UCI Machine Learning Repository. https://doi.org/10.24432/C5HS5C.
- License: Creative Commons Attribution 4.0 International (CC BY 4.0)
  https://creativecommons.org/licenses/by/4.0/
- Landing page: https://archive.ics.uci.edu/dataset/601/ai4i%202020%20predictive%20maintenance%20dataset
- Raw CSV downloaded from UCI: https://archive.ics.uci.edu/ml/machine-learning-databases/00601/ai4i2020.csv
- Download date: 2026-12-22
- Source dataset is synthetic (reflecting industrial predictive-maintenance data).

## Use in PlantTrace

The workspace uses all 348 rows where any of TWF/HDF/PWF/OSF/RNF is 1. This is a failure-event-enriched sample, not a representative prevalence sample. The five mode columns are used as the check outcomes; dates, inspection/check ids, maintenance, reports, profile and incoming raw logs are a synthetic PlantTrace task overlay. No real enterprise or employee data is included.
