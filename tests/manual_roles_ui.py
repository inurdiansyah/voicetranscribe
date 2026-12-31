import os, sys, tempfile
os.environ.update(VT_DATA_DIR=tempfile.mkdtemp(), VT_ADMIN_EMAILS="boss@zero-one-group.com", VT_SECRET_KEY="x"*20)
sys.path.insert(0,'/tmp/vtrepo/repo')
from streamlit.testing.v1 import AppTest
import db, config
db.init_db(); db.add_user("andi@zero-one-group.com"); db.add_user("rina@zero-one-group.com")
a=db.insert_uploaded("rekaman andi","a.mp3","/nope",5,owner_email="andi@zero-one-group.com")
r=db.insert_uploaded("rekaman rina","r.mp3","/nope",5,owner_email="rina@zero-one-group.com")
SRC='''
import streamlit as st
class U(dict):
    is_logged_in=True
    def get(self,k,d=None): return dict.get(self,k,d)
st.user=U(email=%r,email_verified=%r,name="Tes")
st.secrets._secrets = {"auth":{"client_id":"1","client_secret":"2","cookie_secret":"3","redirect_uri":"4"}}
exec(open("/tmp/vtrepo/repo/app.py").read())
'''
def run(email,verified=True):
    at=AppTest.from_string(SRC%(email,verified),default_timeout=30).run()
    return at
def labels(at): return [b.label for b in at.sidebar.button]
for email in ["andi@zero-one-group.com","boss@zero-one-group.com"]:
    at=run(email); print(email,'exc',list(at.exception)); print('  ',[l for l in labels(at)])
for email,v in [("budi@gmail.com",True),("rina2@zero-one-group.com",True),("andi@zero-one-group.com",False)]:
    at=run(email,v); print(email,v,'->',[e.value[:60] for e in at.error]+[w.value[:60] for w in at.warning], 'sidebar btns',len(at.sidebar.button))
# member cannot open other's record
at=AppTest.from_string(SRC%("andi@zero-one-group.com",True),default_timeout=30).run()
at.session_state["selected"]=r; at.run(); print('andi opens rina record ->',[i.value for i in at.info], 'subheader',[s.value for s in at.subheader])
at.session_state["selected"]=a; at.run(); print('andi opens own ->',[s.value for s in at.subheader])
at.session_state["page"]="users"; at.run(); print('member forced users page ->',[s.value for s in at.subheader])
at=AppTest.from_string(SRC%("boss@zero-one-group.com",True),default_timeout=30).run()
at.session_state["selected"]=r; at.run(); print('admin opens rina ->',[s.value for s in at.subheader])
at.session_state["page"]="users"; at.run(); print('admin users page ->',[s.value for s in at.subheader], len(at.toggle),'toggles')
