from flask import Flask,render_template,request,redirect,url_for,session,flash,abort,send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash,check_password_hash
from werkzeug.utils import secure_filename
from pathlib import Path
from datetime import datetime,timedelta,date
from functools import wraps
from email.message import EmailMessage
import pandas as pd, numpy as np, joblib,json,os,secrets,smtplib,ssl,uuid
from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv

B=Path(__file__).resolve().parent
load_dotenv(B/".env")
(B/"instance").mkdir(exist_ok=True); (B/"static"/"uploads").mkdir(parents=True,exist_ok=True)
app=Flask(__name__)
@app.get("/service-worker.js")
def service_worker():
 return send_from_directory(B/"static","service-worker.js",mimetype="application/javascript",headers={"Service-Worker-Allowed":"/","Cache-Control":"no-cache"})
app.config["SECRET_KEY"]=os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["PERMANENT_SESSION_LIFETIME"]=timedelta(days=30)
app.config["SQLALCHEMY_DATABASE_URI"]="sqlite:///"+str(B/"instance"/"app.db"); app.config["SQLALCHEMY_TRACK_MODIFICATIONS"]=False
app.config["MAX_CONTENT_LENGTH"]=3*1024*1024
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=bool(os.getenv("RENDER")))
db=SQLAlchemy(app)
oauth=OAuth(app)
oauth.register(
 name="facebook",
 client_id=os.getenv("FACEBOOK_CLIENT_ID"),
 client_secret=os.getenv("FACEBOOK_CLIENT_SECRET"),
 access_token_url="https://graph.facebook.com/v19.0/oauth/access_token",
 authorize_url="https://www.facebook.com/v19.0/dialog/oauth",
 api_base_url="https://graph.facebook.com/v19.0/",
 client_kwargs={"scope":"email,public_profile"},
)
HT=joblib.load(B/"models"/"hypertension_pipeline.joblib"); DM=joblib.load(B/"models"/"diabetes_pipeline.joblib")
HM=json.loads((B/"models"/"metrics.json").read_text()); DMET=json.loads((B/"models"/"diabetes_metrics.json").read_text())
REGIONS={1:"Butha-Buthe",2:"Leribe",3:"Berea",4:"Maseru",5:"Mafeteng",6:"Mohale's Hoek",7:"Quthing",8:"Qacha's Nek",9:"Mokhotlong",10:"Thaba-Tseka"}
WEALTH={1:"Lowest",2:"Second",3:"Middle",4:"Fourth",5:"Highest"}
ALLOWED={"png","jpg","jpeg","webp"}

class User(db.Model):
 id=db.Column(db.Integer,primary_key=True); first_name=db.Column(db.String(80),nullable=False); last_name=db.Column(db.String(80),nullable=False); email=db.Column(db.String(160),unique=True,nullable=False); password_hash=db.Column(db.String(255),nullable=False); role=db.Column(db.String(20),default="provider"); active=db.Column(db.Boolean,default=False); approval_status=db.Column(db.String(20),default="pending"); facility=db.Column(db.String(160)); photo=db.Column(db.String(255)); failed_attempts=db.Column(db.Integer,default=0); deactivated_reason=db.Column(db.String(160)); last_login=db.Column(db.DateTime); created_at=db.Column(db.DateTime,default=datetime.utcnow)
class SocialIdentity(db.Model):
 id=db.Column(db.Integer,primary_key=True)
 provider=db.Column(db.String(30),nullable=False)
 subject=db.Column(db.String(160),nullable=False)
 user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False)
 __table_args__=(db.UniqueConstraint("provider","subject",name="uq_social_provider_subject"),)
class Assessment(db.Model):
 id=db.Column(db.Integer,primary_key=True); provider_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False); reference=db.Column(db.String(60)); ht_probability=db.Column(db.Float); dm_probability=db.Column(db.Float); ht_level=db.Column(db.String(20)); dm_level=db.Column(db.String(20)); ht_explanation=db.Column(db.Text); dm_explanation=db.Column(db.Text); created_at=db.Column(db.DateTime,default=datetime.utcnow)
class ActivityLog(db.Model):
 id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("user.id")); action=db.Column(db.String(100),nullable=False); detail=db.Column(db.String(255)); created_at=db.Column(db.DateTime,default=datetime.utcnow)
class ResetToken(db.Model):
 id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey("user.id")); token=db.Column(db.String(100),unique=True); expires=db.Column(db.DateTime); used=db.Column(db.Boolean,default=False)

def log_activity(action,detail="",user_id=None):
 try:
  db.session.add(ActivityLog(user_id=user_id or session.get("uid"),action=action,detail=detail));db.session.commit()
 except Exception:
  db.session.rollback()

def me(): return db.session.get(User,session.get("uid")) if session.get("uid") else None
@app.context_processor
def context(): return {"me":me()}
def roles(*allowed):
 def deco(fn):
  @wraps(fn)
  def wrap(*a,**k):
   u=me()
   if not u:return redirect(url_for("login"))
   if not u.active or (u.role=="provider" and u.approval_status!="approved"):
    session.clear();flash("Your provider account is awaiting administrator approval or is inactive.","danger");return redirect(url_for("login"))
   if u.role not in allowed:abort(403)
   return fn(*a,**k)
  return wrap
 return deco
def band(p): return "Lower" if p<.30 else "Moderate" if p<.60 else "Elevated"
def save_photo(file):
 if not file or not file.filename:return None
 ext=file.filename.rsplit(".",1)[-1].lower()
 if ext not in ALLOWED:return None
 name=f"{uuid.uuid4().hex}.{ext}";file.save(B/"static"/"uploads"/name);return name
def send_reset_email(to, link):
    host=os.getenv("SMTP_HOST","smtp.gmail.com");port=int(os.getenv("SMTP_PORT","587"))
    username=os.getenv("SMTP_USERNAME");password=os.getenv("SMTP_APP_PASSWORD")

    if not username or not password:
        raise RuntimeError("SMTP_USERNAME / SMTP_APP_PASSWORD not configured")

    msg=EmailMessage()
    msg["Subject"]="HyperGlyco password reset"
    msg["From"]=username
    msg["To"]=to

    # Plain-text fallback
    msg.set_content(f"""Hello,

A password reset was requested for your HyperGlyco account.

Open this link within 30 minutes:

{link}

If you did not request this, you can ignore this email.
""")

    # HTML version — same message, but the link is a button
    msg.add_alternative(f"""
    <!DOCTYPE html>
    <html>
    <body>
        <p>Hello,</p>

        <p>A password reset was requested for your HyperGlyco account.</p>

        <p>Open this link within 30 minutes:</p>

        <p>
            <a href="{link}"
               style="
                   display:inline-block;
                   background:#ff805c;
                   color:#ffffff;
                   padding:12px 22px;
                   text-decoration:none;
                   border-radius:8px;
                   font-weight:600;
               ">
                Reset Password
            </a>
        </p>

        <p>If you did not request this, you can ignore this email.</p>
    </body>
    </html>
    """, subtype="html")

    ctx=ssl.create_default_context()

    with smtplib.SMTP(host,port,timeout=20) as s:
        s.ehlo()
        s.starttls(context=ctx)
        s.ehlo()
        s.login(username,password)
        s.send_message(msg)

# SHAP: explain each disease-specific head, then aggregate one-hot features to human labels.
def shap_explain(pipe,row,disease):
 try:
  import shap
  pre=pipe.named_steps.get("pre") or pipe.named_steps.get("preprocessor")
  rf=pipe.named_steps.get("rf") or pipe.named_steps.get("classifier") or list(pipe.named_steps.values())[-1]
  xt=pre.transform(row)
  if hasattr(xt,"toarray"): xt=xt.toarray()
  names=list(pre.get_feature_names_out())
  ex=shap.TreeExplainer(rf)
  vals=ex.shap_values(xt)
  if isinstance(vals,list): v=np.asarray(vals[1])[0]
  else:
   arr=np.asarray(vals)
   if arr.ndim==3: v=arr[0,:,1]
   elif arr.ndim==2: v=arr[0]
   else:v=arr.reshape(-1)
  groups={}
  if disease=="ht":
   mapping={"v012":"Age","bmi":"BMI","v463a":"Smoking","v190":"Wealth group","v025":"Residence","v024":"Region"}
  else:
   mapping={"Age":"Age","Gender":"Gender","Polyuria":"Frequent urination","Polydipsia":"Excessive thirst","sudden weight loss":"Sudden weight loss","weakness":"Weakness","Polyphagia":"Increased hunger","Genital thrush":"Genital thrush","visual blurring":"Visual blurring","Itching":"Itching","Irritability":"Irritability","delayed healing":"Delayed healing","partial paresis":"Partial paresis","muscle stiffness":"Muscle stiffness","Alopecia":"Alopecia","Obesity":"Obesity"}
  for fname,val in zip(names,v):
   raw=fname.split("__",1)[-1]
   label=None
   for key,human in mapping.items():
    if raw==key or raw.startswith(key+"_"):
     label=human;break
   label=label or raw
   groups[label]=groups.get(label,0.0)+float(val)
  ranked=sorted(groups.items(),key=lambda x:abs(x[1]),reverse=True)[:6]
  maxabs=max([abs(x[1]) for x in ranked] or [1])
  return [{"feature":k,"value":v,"direction":"higher" if v>0 else "lower","strength":"Strong" if abs(v)>=maxabs*.66 else "Moderate" if abs(v)>=maxabs*.33 else "Small"} for k,v in ranked]
 except Exception as e:
  return []

@app.route("/")
def home():return render_template("index.html")
@app.route("/learn")
def learn():return render_template("learn.html")
@app.route("/symptoms",methods=["GET","POST"])
def symptoms():
 result=None
 if request.method=="POST":
  s=set(request.form.getlist("symptoms"))
  urgent=bool(s&{"chest_pain","breathing","fainting","confusion","weakness_speech"})
  result="urgent" if urgent else ("check" if s else "none")
 return render_template("symptoms.html",result=result)
@app.route("/facilities")
def facilities():return render_template("facilities.html")

@app.route("/provider-signup",methods=["GET","POST"])
def provider_signup():
 if request.method=="POST":
  f=request.form;email=f["email"].strip().lower()
  if User.query.filter_by(email=email).first():flash("An account already uses this email.","danger")
  elif f["password"]!=f["confirm_password"]:flash("Passwords do not match.","danger")
  else:
   photo=save_photo(request.files.get("photo"))
   u=User(first_name=f["first_name"],last_name=f["last_name"],email=email,password_hash=generate_password_hash(f["password"]),role="provider",facility=f.get("facility"),photo=photo,active=False,approval_status="pending")
   db.session.add(u);db.session.commit();flash("Registration submitted. An administrator must approve your provider account before you can sign in.","success");return redirect(url_for("login"))
 return render_template("signup.html")
@app.route("/login",methods=["GET","POST"])
def login():
 if request.method=="POST":
  email=request.form["email"].strip().lower();u=User.query.filter_by(email=email).first()
  if not u:
   flash("Invalid email or password.","danger")
  elif not u.active:
   flash("This account is inactive. Contact an administrator.","danger")
  elif not check_password_hash(u.password_hash,request.form["password"]):
   u.failed_attempts=(u.failed_attempts or 0)+1
   remaining=max(0,5-u.failed_attempts)
   if u.failed_attempts>=5:
    u.active=False;u.deactivated_reason="Automatically deactivated after 5 failed sign-in attempts"
    db.session.commit();log_activity("Account auto-deactivated",f"{u.first_name} {u.last_name} reached 5 consecutive failed sign-in attempts",u.id);flash("This account has been deactivated after 5 incorrect password attempts. Contact an administrator.","danger")
   else:
    db.session.commit();flash(f"Invalid email or password. {remaining} attempt{'s' if remaining!=1 else ''} remaining before deactivation.","danger")
  elif u.role=="provider" and u.approval_status=="pending":flash("Your provider registration is awaiting administrator approval.","danger")
  elif u.role=="provider" and u.approval_status=="rejected":flash("Your provider registration was not approved.","danger")
  else:
   u.failed_attempts=0;u.deactivated_reason=None;u.last_login=datetime.utcnow();db.session.commit()
   session.clear();session["uid"]=u.id
   session.permanent=request.form.get("remember_me")=="1"
   log_activity("Signed in",f"{u.first_name} {u.last_name} signed in",u.id)
   return redirect(url_for("admin" if u.role=="admin" else "provider"))
 return render_template("login.html")

@app.route("/auth/facebook")
def facebook_login():
 if not os.getenv("FACEBOOK_CLIENT_ID") or not os.getenv("FACEBOOK_CLIENT_SECRET"):
  flash("Facebook sign-in is not configured yet. Please use email and password.","danger")
  return redirect(url_for("login"))
 callback=url_for("facebook_callback",_external=True)
 return oauth.facebook.authorize_redirect(callback)

@app.route("/auth/facebook/callback")
def facebook_callback():
 if request.args.get("error"):
  flash("Facebook sign-in was cancelled or could not be completed.","danger")
  return redirect(url_for("login"))
 try:
  token=oauth.facebook.authorize_access_token()
  response=oauth.facebook.get("me?fields=id,first_name,last_name,email",token=token)
  profile=response.json()
  facebook_id=str(profile.get("id","")).strip()
  email=(profile.get("email") or "").strip().lower()
  if not facebook_id or not email:
   flash("Facebook did not provide an email address. Enable email permission or use email sign-in.","danger")
   return redirect(url_for("login"))
  identity=SocialIdentity.query.filter_by(provider="facebook",subject=facebook_id).first()
  if identity:
   user=db.session.get(User,identity.user_id)
  else:
   user=User.query.filter_by(email=email).first()
   if user:
    identity=SocialIdentity(provider="facebook",subject=facebook_id,user_id=user.id)
    db.session.add(identity)
   else:
    first=(profile.get("first_name") or "Facebook").strip()[:80]
    last=(profile.get("last_name") or "User").strip()[:80]
    user=User(first_name=first,last_name=last,email=email,password_hash=generate_password_hash(secrets.token_urlsafe(40)),role="provider",active=False,approval_status="pending")
    db.session.add(user)
    db.session.flush()
    db.session.add(SocialIdentity(provider="facebook",subject=facebook_id,user_id=user.id))
    db.session.commit()
    flash("Your Facebook account has been registered. Provider access requires administrator approval.","success")
    return redirect(url_for("login"))
  if not user:
   abort(403)
  if not user.active:
   flash("Your account is awaiting approval or is inactive. Contact an administrator if you need help.","danger")
   return redirect(url_for("login"))
  if user.role=="provider" and user.approval_status!="approved":
   flash("Your provider registration is awaiting administrator approval.","danger")
   return redirect(url_for("login"))
  session.clear()
  session["uid"]=user.id
  session.permanent=True
  user.last_login=datetime.utcnow()
  user.failed_attempts=0
  db.session.commit()
  log_activity("Signed in with Facebook",f"{user.first_name} {user.last_name} signed in",user.id)
  return redirect(url_for("admin" if user.role=="admin" else "provider"))
 except Exception:
  db.session.rollback()
  app.logger.exception("Facebook OAuth sign-in failed")
  flash("Facebook sign-in could not be completed. Please try again or use email sign-in.","danger")
  return redirect(url_for("login"))

@app.route("/logout")
def logout():session.clear();return redirect(url_for("home"))
@app.route("/forgot",methods=["GET","POST"])
def forgot():
 if request.method=="POST":
  u=User.query.filter_by(email=request.form["email"].strip().lower(),active=True).first()
  if u:
   t=ResetToken(user_id=u.id,token=secrets.token_urlsafe(32),expires=datetime.utcnow()+timedelta(minutes=30));db.session.add(t);db.session.commit()
   try:send_reset_email(u.email,url_for("reset",token=t.token,_external=True))
   except Exception as e: app.logger.error("Reset email failed: %s",e)
  flash("If an active account matches that email, a password-reset message has been sent.","success")
 return render_template("forgot.html")
@app.route("/reset/<token>",methods=["GET","POST"])
def reset(token):
 t=ResetToken.query.filter_by(token=token,used=False).first()
 if not t or t.expires<datetime.utcnow():abort(404)
 if request.method=="POST":
  if request.form["password"]!=request.form["confirm_password"]:flash("Passwords do not match.","danger")
  else:
   u=db.session.get(User,t.user_id);u.password_hash=generate_password_hash(request.form["password"]);t.used=True;db.session.commit();flash("Password changed. You can sign in.","success");return redirect(url_for("login"))
 return render_template("reset.html")
@app.route("/account",methods=["GET","POST"])
@roles("provider","admin")
def account():
 if request.method=="POST":
  action=request.form.get("action","password")
  if action=="profile":
   me().first_name=request.form["first_name"];me().last_name=request.form["last_name"];me().facility=request.form.get("facility")
   p=save_photo(request.files.get("photo"))
   if p:me().photo=p
   db.session.commit();flash("Profile updated.","success")
  elif check_password_hash(me().password_hash,request.form["current_password"]) and request.form["new_password"]==request.form["confirm_password"]:
   me().password_hash=generate_password_hash(request.form["new_password"]);db.session.commit();flash("Password updated.","success")
  else:flash("Check your current password and confirmation.","danger")
 return render_template("account.html")

@app.route("/provider")
@roles("provider")
def provider():
 items=Assessment.query.filter_by(provider_id=me().id).order_by(Assessment.created_at.desc()).limit(10).all()
 return render_template("provider.html",items=items)
@app.route("/assessment",methods=["GET","POST"])
@roles("provider")
def assessment():
 if request.method=="POST":
  try:
   f=request.form;age=int(f["age"]);height=float(f["height"]);weight=float(f["weight"]);bmi=round(weight/(height/100)**2,1)
   hrow=pd.DataFrame([{"v012":age,"bmi":bmi,"v463a":int(f["smoking"]),"v190":int(f["wealth"]),"v025":int(f["residence"]),"v024":int(f["region"])}])
   yn=lambda n:"Yes" if f.get(n)=="1" else "No"
   drow=pd.DataFrame([{"Age":age,"Gender":f["gender"],"Polyuria":yn("polyuria"),"Polydipsia":yn("polydipsia"),"sudden weight loss":yn("weight_loss"),"weakness":yn("weakness"),"Polyphagia":yn("polyphagia"),"Genital thrush":yn("thrush"),"visual blurring":yn("blurred"),"Itching":yn("itching"),"Irritability":yn("irritability"),"delayed healing":yn("healing"),"partial paresis":yn("paresis"),"muscle stiffness":yn("stiffness"),"Alopecia":yn("alopecia"),"Obesity":yn("obesity")}])
   hp=float(HT.predict_proba(hrow)[0,1]);dp=float(DM.predict_proba(drow)[0,1])
   hx=shap_explain(HT,hrow,"ht");dx=shap_explain(DM,drow,"dm")
   a=Assessment(provider_id=me().id,reference=f.get("reference","").strip() or "Not recorded",ht_probability=hp,dm_probability=dp,ht_level=band(hp),dm_level=band(dp),ht_explanation=json.dumps(hx),dm_explanation=json.dumps(dx));db.session.add(a);db.session.commit();log_activity("Assessment created",f"Assessment {a.reference}: hypertension {a.ht_level}, diabetes {a.dm_level}",me().id);return redirect(url_for("result",aid=a.id))
  except Exception as e:app.logger.exception(e);flash("Please check all assessment values.","danger")
 return render_template("assessment.html",regions=REGIONS,wealth=WEALTH)
@app.route("/result/<int:aid>")
@roles("provider","admin")
def result(aid):
 a=db.session.get(Assessment,aid) or abort(404)
 if me().role=="provider" and a.provider_id!=me().id:abort(403)
 return render_template("result.html",a=a,hx=json.loads(a.ht_explanation or "[]"),dx=json.loads(a.dm_explanation or "[]"))

def admin_data():
 users=User.query.order_by(User.created_at.desc()).all();ass=Assessment.query.all()
 days=[date.today()-timedelta(days=i) for i in range(6,-1,-1)]
 analytics={"days":[d.strftime("%a") for d in days],"activity":[Assessment.query.filter(db.func.date(Assessment.created_at)==d.isoformat()).count() for d in days],"ht":[sum(1 for a in ass if a.ht_level==x) for x in ["Lower","Moderate","Elevated"]],"dm":[sum(1 for a in ass if a.dm_level==x) for x in ["Lower","Moderate","Elevated"]],"active":sum(1 for u in users if u.active),"inactive":sum(1 for u in users if not u.active),"pending":sum(1 for u in users if u.role=="provider" and u.approval_status=="pending")}
 return users,ass,analytics

@app.route("/admin")
@roles("admin")
def admin():
 users,ass,analytics=admin_data();recent_logs=ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(3).all()
 return render_template("admin.html",users=users,assessments=len(ass),providers=sum(1 for u in users if u.role=="provider"),analytics=analytics,recent_logs=recent_logs)

@app.route("/admin/users")
@roles("admin")
def admin_users():
 users,ass,analytics=admin_data();return render_template("admin_users.html",users=users,analytics=analytics)

@app.route("/admin/approvals")
@roles("admin")
def admin_approvals():
 users,ass,analytics=admin_data();return render_template("admin_approvals.html",users=users,analytics=analytics)

@app.route("/admin/analytics")
@roles("admin")
def admin_analytics():
 users,ass,analytics=admin_data();return render_template("admin_analytics.html",analytics=analytics)

@app.route("/admin/activity")
@roles("admin")
def admin_activity():
 logs=ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(200).all();return render_template("admin_activity.html",logs=logs)
@app.route("/admin/model")
@roles("admin")
def model_info():return render_template("model.html",hm=HM,dm=DMET)
@app.route("/admin/users/<int:uid>/approve",methods=["POST"])
@roles("admin")
def approve(uid):
 u=db.session.get(User,uid) or abort(404);u.approval_status="approved";u.active=True;db.session.commit();log_activity("Provider approved",f"{u.first_name} {u.last_name} was approved");flash("Provider approved.","success");return redirect(url_for("admin_approvals"))
@app.route("/admin/users/<int:uid>/reject",methods=["POST"])
@roles("admin")
def reject(uid):
 u=db.session.get(User,uid) or abort(404);u.approval_status="rejected";u.active=False;db.session.commit();log_activity("Provider rejected",f"{u.first_name} {u.last_name} was rejected");return redirect(url_for("admin_approvals"))
@app.route("/admin/users/new",methods=["GET","POST"])
@roles("admin")
def user_new():
 if request.method=="POST":
  f=request.form;email=f["email"].strip().lower()
  if User.query.filter_by(email=email).first():flash("Email already exists.","danger")
  else:
   p=save_photo(request.files.get("photo"));role=f["role"];db.session.add(User(first_name=f["first_name"],last_name=f["last_name"],email=email,password_hash=generate_password_hash(f["password"]),role=role,facility=f.get("facility"),photo=p,active=True,approval_status="approved"));db.session.commit();return redirect(url_for("admin_users"))
 return render_template("user_form.html",u=None)
@app.route("/admin/users/<int:uid>/edit",methods=["GET","POST"])
@roles("admin")
def user_edit(uid):
 u=db.session.get(User,uid) or abort(404)
 if request.method=="POST":
  f=request.form;u.first_name=f["first_name"];u.last_name=f["last_name"];u.email=f["email"];u.role=f["role"];u.facility=f.get("facility");p=save_photo(request.files.get("photo"));u.photo=p or u.photo;db.session.commit();return redirect(url_for("admin_users"))
 return render_template("user_form.html",u=u)
@app.route("/admin/users/<int:uid>/toggle",methods=["POST"])
@roles("admin")
def user_toggle(uid):
 u=db.session.get(User,uid) or abort(404)
 if u.id!=me().id:
  u.active=not u.active
  if u.active:
   u.failed_attempts=0;u.deactivated_reason=None
  db.session.commit()
 return redirect(url_for("admin_users"))
@app.route("/admin/users/<int:uid>/delete",methods=["POST"])
@roles("admin")
def user_delete(uid):
 u=db.session.get(User,uid) or abort(404)
 if u.id!=me().id and not Assessment.query.filter_by(provider_id=u.id).first():db.session.delete(u);db.session.commit()
 else:flash("Deactivate this account instead; it owns assessment history or is your current account.","danger")
 return redirect(url_for("admin_users"))

def initialize_database():
 with app.app_context():
  db.create_all()
  email=os.getenv("ADMIN_EMAIL")
  password=os.getenv("ADMIN_PASSWORD")
  if email and password and not User.query.filter_by(role="admin").first():
   db.session.add(User(first_name="System",last_name="Administrator",email=email.strip().lower(),password_hash=generate_password_hash(password),role="admin",active=True,approval_status="approved"));db.session.commit()

initialize_database()

if __name__=="__main__":
 app.run(debug=False,host="0.0.0.0",port=int(os.getenv("PORT","5000")))
