from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, confusion_matrix

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / 'models'
OUT.mkdir(exist_ok=True)

def evaluate(name, X, y, preprocessor, models):
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
    results = {}
    for model_name, model in models.items():
        pipe = Pipeline([('pre', preprocessor), ('model', model)])
        pipe.fit(Xtr, ytr)
        pred = pipe.predict(Xte)
        prob = pipe.predict_proba(Xte)[:, 1]
        results[model_name] = {
            'records_used': int(len(X)),
            'train_records': int(len(Xtr)),
            'test_records': int(len(Xte)),
            'accuracy': float(accuracy_score(yte, pred)),
            'precision': float(precision_score(yte, pred, zero_division=0)),
            'recall': float(recall_score(yte, pred, zero_division=0)),
            'f1': float(f1_score(yte, pred, zero_division=0)),
            'roc_auc': float(roc_auc_score(yte, prob)),
            'confusion_matrix': confusion_matrix(yte, pred).tolist(),
        }
    return results

# Hypertension: same cohort, predictors and target definition as existing project.
df = pd.read_stata(BASE/'data'/'LSIR71FL.DTA', convert_categoricals=False)
valid = df.sbpaves.between(70,250) & df.sbpaved.between(40,160)
d = df.loc[valid, ['v012','v445','v463a','v190','v025','v024','sbpaves','sbpaved']].copy()
d['bmi'] = d.v445 / 100
d.loc[~d.bmi.between(12,70), 'bmi'] = np.nan
d['hypertension'] = ((d.sbpaves >= 140) | (d.sbpaved >= 90)).astype(int)
h_features = ['v012','bmi','v463a','v190','v025','v024']
Xh, yh = d[h_features], d.hypertension
h_pre = ColumnTransformer([
    ('num', Pipeline([('imputer', SimpleImputer(strategy='median'))]), ['v012','bmi']),
    ('cat', Pipeline([('imputer', SimpleImputer(strategy='most_frequent')), ('onehot', OneHotEncoder(handle_unknown='ignore'))]), ['v463a','v190','v025','v024'])
])
h_ratio = (yh == 0).sum() / max((yh == 1).sum(), 1)
h_models = {
    'Logistic Regression': LogisticRegression(max_iter=2000, class_weight='balanced', random_state=42),
    'Random Forest': RandomForestClassifier(n_estimators=350, max_depth=8, min_samples_leaf=8, class_weight='balanced', random_state=42),
    'XGBoost': XGBClassifier(n_estimators=350, max_depth=4, learning_rate=0.05, subsample=0.9, colsample_bytree=0.9, scale_pos_weight=h_ratio, eval_metric='logloss', random_state=42, n_jobs=4),
}

# Diabetes: same 520-row dataset and predictor set used by the saved project pipeline.
dd = pd.read_csv(BASE/'data'/'diabetes_data_upload.csv')
d_features = [c for c in dd.columns if c != 'class']
Xd = dd[d_features].copy()
yd = dd['class'].astype(str).str.strip().str.lower().eq('positive').astype(int)
d_num = ['Age']
d_cat = [c for c in d_features if c not in d_num]
d_pre = ColumnTransformer([
    ('num', Pipeline([('imputer', SimpleImputer(strategy='median'))]), d_num),
    ('cat', Pipeline([('imputer', SimpleImputer(strategy='most_frequent')), ('onehot', OneHotEncoder(handle_unknown='ignore'))]), d_cat)
])
d_ratio = (yd == 0).sum() / max((yd == 1).sum(), 1)
d_models = {
    'Logistic Regression': LogisticRegression(max_iter=2000, class_weight='balanced', random_state=42),
    'Random Forest': RandomForestClassifier(n_estimators=500, max_depth=10, min_samples_leaf=2, class_weight='balanced', random_state=42),
    'XGBoost': XGBClassifier(n_estimators=350, max_depth=4, learning_rate=0.05, subsample=0.9, colsample_bytree=0.9, scale_pos_weight=d_ratio, eval_metric='logloss', random_state=42, n_jobs=4),
}

all_results = {
    'hypertension': evaluate('hypertension', Xh, yh, h_pre, h_models),
    'diabetes': evaluate('diabetes', Xd, yd, d_pre, d_models),
}
(OUT/'algorithm_comparison.json').write_text(json.dumps(all_results, indent=2))
rows=[]
for outcome, models in all_results.items():
    for algorithm, r in models.items():
        rows.append({'outcome': outcome, 'algorithm': algorithm, **{k:v for k,v in r.items() if k != 'confusion_matrix'}})
pd.DataFrame(rows).to_csv(OUT/'algorithm_comparison.csv', index=False)
print(json.dumps(all_results, indent=2))
