# Heat-risk demonstration walkthrough

1. Open **Heat Risk Forecast**. The interface starts with the Clement Town archived example and category map.
2. Confirm region **Clement Town**, horizon **24 hours**, and target acquisition **17 May 2026** with 400/400 predictions.
3. Expand **Advanced options** and select **Ridge Regression**. The method is a demonstration default, not the strongest validation benchmark.
4. Confirm the map contains 400 cells: 0 low, 391 moderate, 9 high. Counts total 400; classification coverage is 100%.
5. Select a polygon. The selected cell’s category, predicted LST, NDVI, target acquisition and grid ID appear. Expand **Technical details** to inspect frozen P50/P90 and retrospective values.
6. Select **Predicted LST** to see the continuous temperature layer, or **Observed Heat Risk · retrospective** to inspect validation labels. These observed values are not model inputs.
7. Open **How the categories work** for boundary rules and the reference version. The app describes relative surface heat risk, not validated health risk.
8. Open **Research & Analytics → Heat Risk Evaluation** to review seasonal support, six-method metrics, acquisition-balanced metrics and a confusion matrix. JJA is unavailable because only four reference acquisitions passed the cutoff and eligibility rules.
9. Open **Research & Analytics → AI Prediction Lab** to replay an approved validation record with a saved model. The replay is not new forecasting or retraining.

The demo works with local prepared data and the local API. The map is offline by default; an optional attributed basemap can be enabled explicitly.
