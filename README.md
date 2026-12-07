# HyperGlyco

**Hypertension & Diabetes Risk Prediction System**

## Overview
HyperGlyco is a Flask web application for research into explainable hypertension and diabetes risk estimation. An approved healthcare provider completes one assessment and receives results from two independently trained Random Forest pipelines, with SHAP-based feature explanations. It is **not** a clinical diagnosis tool.

## Features
- Public pages: Home, Learn, Symptoms and Find Care
- Provider registration with administrator approval
- Sign-in with **Show/Hide password**, Remember Me and password recovery
- Combined hypertension and diabetes assessment and results
- SHAP explanations and provider assessment history
- Administrator users, approvals, analytics, activity logs and model evidence
- Profile management and light/dark theme

## Technologies
Python, Flask, Flask-SQLAlchemy, SQLite, scikit-learn (Random Forest), SHAP, HTML, CSS and JavaScript.

## Folder guide
- `app.py` — Flask routes, application logic and database interactions
- `templates/` — HTML pages, including `login.html`
- `static/css/style.css` — interface styling
- `static/js/app.js` — client-side interactions
- `models/` — two trained `.joblib` pipelines and evaluation `.json` files
- `ml/` — machine-learning scripts and integrated prediction engine
- `instance/` — SQLite database (if present)
- `data/` — model development datasets
- `requirements.txt` — Python dependencies
- `.env.example` — example configuration; create your own private `.env`

## Setup on Windows (PowerShell)
Extract the ZIP and open PowerShell inside the **HyperGlyco** folder containing `app.py`.

```powershell
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```


## Start the application
```powershell
python app.py
```
Open **http://127.0.0.1:5000**. Stop the server using `Ctrl+C`. On later runs, activate the existing virtual environment and run `python app.py` again.

For an existing installation that needs database schema updates, make a backup first and run `python upgrade_database.py` if required.

## Roles and workflow
**Public users** can read health information, check symptom guidance and search for nearby healthcare facilities.

**Healthcare providers** register, wait for approval, sign in, complete a single combined assessment, inspect both risk estimates and explanations, and review their history.

**Administrators** manage accounts and approvals, review analytics, audit activity and inspect model evaluation metrics.

## Administrator setup
Set private `ADMIN_EMAIL`, `ADMIN_PASSWORD` and `SECRET_KEY` environment variables before first startup. Never commit credentials. Existing accounts must be managed separately. Use fictional data only for public demonstrations.

## Models and results
- `hypertension_pipeline.joblib` — trained on relevant Lesotho DHS records.
- `diabetes_pipeline.joblib` — trained on a separately labelled diabetes dataset.
- `metrics.json` and `diabetes_metrics.json` — evaluation information, **not** extra models.

These are **two distinct trained models within one integrated prediction system**, not one model trained on a merged dataset. SHAP describes how features affected a model estimate, not medical causation.

## Limitations and responsible use
The hypertension training sample consists of women aged 15–49 with usable survey blood-pressure measurements. The diabetes dataset is comparatively small and has not been established as representative of Lesotho. Risk categories are research thresholds, not clinically validated cutoffs. Do not use outputs as a diagnosis or treatment decision. Use non-identifying assessment references in demonstrations.

## Troubleshooting
- `ModuleNotFoundError`: activate the environment and run `pip install -r requirements.txt`.
- Missing `dotenv`: run `pip install python-dotenv`.
- Password reset email missing: verify SMTP configuration and internet connection.
- Old styles still showing: refresh the browser using `Ctrl+F5`.
- Never share the `.env` file or real patient data in support requests.
