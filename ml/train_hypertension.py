
from pathlib import Path
import pandas as pd, numpy as np, joblib, json
from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, confusion_matrix

BASE=Path(__file__).resolve().parents[1]
df=pd.read_stata(BASE/"data"/"LSIR71FL.DTA",convert_categoricals=False)
valid=df.sbpaves.between(70,250)&df.sbpaved.between(40,160)
d=df.loc[valid,["v012","v445","v463a","v190","v025","v024","sbpaves","sbpaved"]].copy()
d["bmi"]=d.v445/100
d.loc[~d.bmi.between(12,70),"bmi"]=np.nan
d["hypertension"]=((d.sbpaves>=140)|(d.sbpaved>=90)).astype(int)
features=["v012","bmi","v463a","v190","v025","v024"]
X,y=d[features],d.hypertension
pre=ColumnTransformer([
 ("num",Pipeline([("imputer",SimpleImputer(strategy="median"))]),["v012","bmi"]),
 ("cat",Pipeline([("imputer",SimpleImputer(strategy="most_frequent")),("onehot",OneHotEncoder(handle_unknown="ignore"))]),["v463a","v190","v025","v024"])
])
model=RandomForestClassifier(n_estimators=350,max_depth=8,min_samples_leaf=8,class_weight="balanced",random_state=42)
pipe=Pipeline([("pre",pre),("model",model)])
Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=.25,random_state=42,stratify=y)
pipe.fit(Xtr,ytr)
pred=pipe.predict(Xte); prob=pipe.predict_proba(Xte)[:,1]
metrics={"records_used":len(d),"accuracy":accuracy_score(yte,pred),"precision":precision_score(yte,pred),"recall":recall_score(yte,pred),"f1":f1_score(yte,pred),"roc_auc":roc_auc_score(yte,prob),"confusion_matrix":confusion_matrix(yte,pred).tolist()}
joblib.dump(pipe,BASE/"models"/"hypertension_pipeline.joblib")
(BASE/"models"/"metrics.json").write_text(json.dumps(metrics,indent=2))
print(metrics)
