"""Generate global SHAP feature importance plots for the SAVED disease models.
Run: python ml/generate_shap_graphs.py
Plots use mean absolute SHAP contributions across a reproducible sample of records.
"""
from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd
import shap
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / 'static' / 'shap'
OUT.mkdir(parents=True, exist_ok=True)

def hypertension_data():
    df = pd.read_stata(BASE / 'data' / 'LSIR71FL.DTA', convert_categoricals=False)
    valid = df.sbpaves.between(70, 250) & df.sbpaved.between(40, 160)
    df = df.loc[valid, ['v012','v445','v463a','v190','v025','v024']].copy()
    df['bmi'] = df.v445 / 100
    df.loc[~df.bmi.between(12,70),'bmi'] = np.nan
    return df[['v012','bmi','v463a','v190','v025','v024']]

def diabetes_data():
    df = pd.read_csv(BASE / 'data' / 'diabetes_data_upload.csv')
    return df.drop(columns=['class'])

def global_shap(disease, X, display):
    pipe = joblib.load(BASE / 'models' / f'{disease}_pipeline.joblib')
    X = X.sample(n=min(120, len(X)), random_state=42)
    pre = pipe.named_steps['pre']
    model = pipe.steps[-1][1]
    matrix = pre.transform(X)
    if hasattr(matrix,'toarray'): matrix = matrix.toarray()
    matrix = np.asarray(matrix)
    vals = shap.TreeExplainer(model).shap_values(matrix)
    if isinstance(vals, list): vals = np.asarray(vals[1])
    else:
        vals = np.asarray(vals)
        if vals.ndim == 3: vals = vals[:,:,1]
    if vals.shape != matrix.shape:
        raise ValueError(f'SHAP shape {vals.shape} does not match encoded features {matrix.shape}')
    names = list(pre.get_feature_names_out())
    orig_cols = list(X.columns)
    scores = {}
    for col in orig_cols:
        indices = [i for i,n in enumerate(names) if n.split('__',1)[-1] == col or n.split('__',1)[-1].startswith(col+'_')]
        if not indices: raise ValueError(f'No encoded columns found for {col}')
        # Sum contributions of encoded levels per original input variable, per record.
        scores[display.get(col,col)] = float(np.mean(np.abs(vals[:,indices].sum(axis=1))))
    ranked = sorted(scores.items(), key=lambda x:x[1], reverse=True)
    labels = [r[0] for r in ranked[::-1]]
    values = [r[1] for r in ranked[::-1]]
    fig, ax = plt.subplots(figsize=(9, max(4.4, .39*len(labels)+1.2)))
    ax.barh(labels,values,color='#169d90')
    ax.set_xlabel('Mean absolute SHAP value (model probability contribution)')
    ax.set_title(f'{disease.title()} — global SHAP feature importance')
    ax.grid(axis='x',alpha=.15)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(OUT / f'{disease}_importance.png',dpi=160,bbox_inches='tight')
    plt.close(fig)
    return {'model':type(model).__name__, 'sample_size':len(X), 'features':ranked}

ht_labels = {'v012':'Age','bmi':'BMI','v463a':'Smoking','v190':'Wealth group','v025':'Residence','v024':'Region'}
dm_labels = {'Polyuria':'Frequent urination','Polydipsia':'Excessive thirst','Polyphagia':'Increased hunger','sudden weight loss':'Sudden weight loss','Irritability':'Irritability'}
results = {
 'hypertension':global_shap('hypertension',hypertension_data(),ht_labels),
 'diabetes':global_shap('diabetes',diabetes_data(),dm_labels),
}
(OUT/'importance_results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print(json.dumps({k:{'model':v['model'],'sample_size':v['sample_size'],'top_features':v['features'][:6]} for k,v in results.items()},indent=2))
print('Graphs saved to',OUT)
