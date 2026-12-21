import streamlit as st

with st.popover("options"):
    st.checkbox("option 1")

@st.dialog("[important notice]")
def show_notice():
    st.subheader("subheader")
    st.write("12/25 is Christmas!!!!")

if st.button("modal"):
    show_notice()
