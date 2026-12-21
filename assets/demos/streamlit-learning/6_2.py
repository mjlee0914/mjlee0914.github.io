import streamlit as st

def show_dashboard():
    st.title("dashboard screen")

def show_settings():
    st.title("settings screen")

page_dashboard = st.Page(show_dashboard, title="Dashboard")
page_settings = st.Page(show_settings, title="Settings")

pg = st.navigation([page_dashboard, page_settings])

pg.run()
