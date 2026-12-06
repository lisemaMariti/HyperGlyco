import joblib
from pathlib import Path
class UnifiedHealthRiskEngine:
    """One application-level prediction engine with disease-specific heads.
    Each head is trained on the dataset that actually contains its outcome label.
    """
    def __init__(self, base):
        base=Path(base)
        self.hypertension=joblib.load(base/"hypertension_pipeline.joblib")
        self.diabetes=joblib.load(base/"diabetes_pipeline.joblib")
    def predict(self, hypertension_row, diabetes_row):
        return {
            "hypertension": float(self.hypertension.predict_proba(hypertension_row)[0,1]),
            "diabetes": float(self.diabetes.predict_proba(diabetes_row)[0,1])
        }
