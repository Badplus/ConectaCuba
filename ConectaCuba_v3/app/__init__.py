import os
import secrets
import hmac
from flask import Flask, request, session, abort, current_app
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

db=SQLAlchemy(); login_manager=LoginManager(); login_manager.login_view="login"

def auth_stamp(user):
 return hmac.new(current_app.secret_key.encode(), user.password_hash.encode(), "sha256").hexdigest()
OWNER_WHATSAPP=os.getenv("OWNER_WHATSAPP","79939584193")
MUNICIPIOS=["Santiago de Cuba","Palma Soriano","Contramaestre","San Luis","Songo-La Maya","Mella","Segundo Frente","Tercer Frente","Guamá"]
PRODUCTOS=["Plátano","Yuca","Boniato","Malanga","Arroz","Frijoles","Maíz","Tomate","Cebolla","Ajo","Ají","Calabaza","Pepino","Aguacate","Mango","Guayaba","Piña","Limón","Naranja","Carne de cerdo","Pollo","Huevos","Leche","Queso","Aceite","Azúcar","Harina","Otro"]

def create_app():
 app=Flask(__name__,instance_relative_config=True)
 db_url=os.getenv('DATABASE_URL','sqlite:///conectacuba_v3.db')
 production=bool(os.getenv('RENDER')) or os.getenv('APP_ENV','').lower()=='production'
 secret=os.getenv('SECRET_KEY')
 if (production or db_url.startswith(('postgres:', 'postgresql:', 'postgresql+'))) and (not secret or secret=='dev-secret-change-me'):
  raise RuntimeError('Configura SECRET_KEY segura antes de iniciar el servidor.')
 if production and not os.getenv('DATABASE_URL'):
  raise RuntimeError('Configura DATABASE_URL en producción; no se usará una base local.')
 app.config.update(SECRET_KEY=secret or secrets.token_urlsafe(32),
                   SESSION_COOKIE_SECURE=production, SESSION_COOKIE_HTTPONLY=True,
                   SESSION_COOKIE_SAMESITE='Lax', MAX_CONTENT_LENGTH=4*1024*1024)
 if not db_url.startswith('sqlite:'):
  app.config['SQLALCHEMY_ENGINE_OPTIONS']={'pool_pre_ping':True,'pool_size':3,'max_overflow':2,'pool_recycle':300}
 if db_url.startswith('postgres://'): db_url=db_url.replace('postgres://','postgresql+psycopg://',1)
 elif db_url.startswith('postgresql://'): db_url=db_url.replace('postgresql://','postgresql+psycopg://',1)
 app.config['SQLALCHEMY_DATABASE_URI']=db_url
 app.config['SQLALCHEMY_TRACK_MODIFICATIONS']=False
 app.config['TURNSTILE_SITE_KEY']=os.getenv('TURNSTILE_SITE_KEY','')
 app.config['TURNSTILE_SECRET_KEY']=os.getenv('TURNSTILE_SECRET_KEY','')
 app.config['OWNER_WHATSAPP']=OWNER_WHATSAPP
 @app.context_processor
 def security_form_context():
  def csrf_token():
   if '_csrf_token' not in session:
    session['_csrf_token'] = secrets.token_urlsafe(32)
   return session['_csrf_token']
  return {'csrf_token': csrf_token, 'turnstile_site_key': app.config.get('TURNSTILE_SITE_KEY', '')}

 @app.before_request
 def check_form_csrf():
  if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
   expected=session.get('_csrf_token','')
   received=request.form.get('_csrf','') or request.headers.get('X-CSRF-Token','')
   if not isinstance(expected,str) or not expected or not received.isascii() or not hmac.compare_digest(expected, received):
    abort(400, description='Token de seguridad inválido. Recarga la página.')

 db.init_app(app); login_manager.init_app(app)
 from .models import User,Setting
 @login_manager.user_loader
 def load_user(uid):
  try: user=db.session.get(User,int(uid))
  except (ValueError,TypeError): return None
  stamp=session.get('auth_stamp','')
  if not user or not isinstance(stamp,str) or not hmac.compare_digest(stamp,auth_stamp(user)):
   return None
  return user

 @app.after_request
 def security_headers(response):
  response.headers.setdefault('X-Content-Type-Options','nosniff')
  response.headers.setdefault('X-Frame-Options','DENY')
  response.headers.setdefault('Referrer-Policy','strict-origin-when-cross-origin')
  if session.get('_csrf_token') or request.path.startswith(('/admin','/inventory','/account','/new-password')):
   response.headers['Cache-Control']='no-store'
  return response
 from .routes import register_routes
 register_routes(app)
 with app.app_context():
  db.create_all()
  if not Setting.query.first(): db.session.add(Setting(commission=5.0)); db.session.commit()
 return app
