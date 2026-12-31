"""
Pintu masuk server: Streamlit + endpoint rekaman live pada satu port.
Jalankan:  streamlit run server.py     (bukan app.py — app.py tetap skrip UI-nya)
"""
from contextlib import asynccontextmanager

import streamlit as st

import db
import live
import live_api


@asynccontextmanager
async def lifespan(_app):
    db.init_db()
    db.reset_interrupted()
    live.start()          # worker potongan + penutup sesi otomatis hidup sejak server menyala
    yield


app = st.App("app.py", routes=live_api.routes(), lifespan=lifespan)
